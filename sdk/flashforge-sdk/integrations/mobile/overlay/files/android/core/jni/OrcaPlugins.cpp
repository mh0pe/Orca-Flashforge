// SPDX-License-Identifier: AGPL-3.0-only
// JNI exports for the actual pinned Orca plugin host. All strings are standard
// UTF-8 internally and converted through JNI UTF-16, including non-BMP names.
#include <jni.h>
#include <array>
#include <codecvt>
#include <locale>
#include <mutex>
#include <stdexcept>
#include <libslic3r/AppConfig.hpp>
#include <libslic3r/PrintConfig.hpp>
#include "AndroidPluginRuntime.hpp"
#include "AndroidPrinterAgentHost.hpp"
#include "PluginAuditManager.hpp"
#include "OrcaEngine.hpp"

using json = nlohmann::json;
namespace {
enum Method { Page, OpenUrl, Permission, Notice, UiThread, AgentEvent, MainTask, Count };
JavaVM* g_vm = nullptr;
jobject g_listener = nullptr;
std::array<jmethodID, Count> g_methods{};
std::mutex g_listener_mutex;

std::string str(JNIEnv* env, jstring value)
{
    if (!value) return {};
    const auto count = env->GetStringLength(value);
    if (count > 2 * 1024 * 1024) throw std::invalid_argument("Plugin request exceeds its limit");
    const jchar* chars = env->GetStringChars(value, nullptr);
    if (!chars) throw std::bad_alloc();
    std::u16string text(reinterpret_cast<const char16_t*>(chars), count);
    env->ReleaseStringChars(value, chars);
    return std::wstring_convert<std::codecvt_utf8_utf16<char16_t>, char16_t>{}.to_bytes(text);
}

jstring java_string(JNIEnv* env, const std::string& value)
{
    const auto text = std::wstring_convert<std::codecvt_utf8_utf16<char16_t>, char16_t>{}.from_bytes(value);
    return env->NewString(reinterpret_cast<const jchar*>(text.data()), static_cast<jsize>(text.size()));
}

template<class Fn> jstring guarded(JNIEnv* env, Fn&& fn)
{
    json out;
    try { out = fn(); }
    catch (const std::exception& ex) { out = {{"error", ex.what()}}; }
    catch (...) { out = {{"error", "Unknown native error"}}; }
    if (env->ExceptionCheck()) return nullptr;
    try { return java_string(env, out.dump(-1, ' ', false, json::error_handler_t::replace)); }
    catch (...) { return env->NewStringUTF("{\"error\":\"Native response encoding failed\"}"); }
}

struct JvmThread {
    JavaVM* vm = nullptr;
    JNIEnv* env = nullptr;
    bool attached = false;
    JvmThread() {
        { std::lock_guard<std::mutex> lock(g_listener_mutex); vm = g_vm; }
        if (!vm) return;
        const auto state = vm->GetEnv(reinterpret_cast<void**>(&env), JNI_VERSION_1_6);
        if (state == JNI_EDETACHED) {
            if (vm->AttachCurrentThread(&env, nullptr) != JNI_OK) { env = nullptr; return; }
            attached = true;
        } else if (state != JNI_OK) env = nullptr;
    }
    ~JvmThread() { if (attached) vm->DetachCurrentThread(); }
};

template<class Fn> bool call_listener(Method slot, bool absent, Fn&& invoke)
{
    JvmThread thread;
    auto* env = thread.env;
    if (!env || env->PushLocalFrame(8) < 0) return absent;
    jobject listener = nullptr;
    jmethodID method = nullptr;
    {
        std::lock_guard<std::mutex> lock(g_listener_mutex);
        if (g_listener) listener = env->NewLocalRef(g_listener);
        method = g_methods[slot];
    }
    bool result = absent;
    try {
        if (listener && method) result = invoke(env, listener, method);
    } catch (...) { result = absent; }
    if (env->ExceptionCheck()) { env->ExceptionClear(); result = absent; }
    env->PopLocalFrame(nullptr);
    return result;
}

void post_page_message(const std::string& key, const std::string& cap, const std::string& message)
{
    call_listener(Page, false, [&](JNIEnv* e, jobject o, jmethodID m) {
        e->CallVoidMethod(o, m, java_string(e, key), java_string(e, cap), java_string(e, message)); return true;
    });
}
void open_url(const std::string& url)
{
    call_listener(OpenUrl, false, [&](JNIEnv* e, jobject o, jmethodID m) {
        e->CallVoidMethod(o, m, java_string(e, url)); return true;
    });
}
bool permission_prompt(uint64_t id, const std::string& key, const std::string& message)
{
    return call_listener(Permission, false, [&](JNIEnv* e, jobject o, jmethodID m) {
        return e->CallBooleanMethod(o, m, static_cast<jlong>(id), java_string(e, key), java_string(e, message)) == JNI_TRUE;
    });
}
void permission_notice(const std::string& key, const std::string& message)
{
    call_listener(Notice, false, [&](JNIEnv* e, jobject o, jmethodID m) {
        e->CallVoidMethod(o, m, java_string(e, key), java_string(e, message)); return true;
    });
}
bool is_ui_thread()
{
    return call_listener(UiThread, true, [](JNIEnv* e, jobject o, jmethodID m) {
        return e->CallBooleanMethod(o, m) == JNI_TRUE;
    });
}
void agent_event(uint64_t id, const std::string& message)
{
    call_listener(AgentEvent, false, [&](JNIEnv* e, jobject o, jmethodID m) {
        e->CallVoidMethod(o, m, static_cast<jlong>(id), java_string(e, message)); return true;
    });
}
bool main_task(uint64_t id)
{
    return call_listener(MainTask, false, [&](JNIEnv* e, jobject o, jmethodID m) {
        return e->CallBooleanMethod(o, m, static_cast<jlong>(id)) == JNI_TRUE;
    });
}
} // namespace

extern "C" {
JNIEXPORT jstring JNICALL Java_app_orcaandroid_plugins_PluginNative_start(JNIEnv* env, jobject, jstring cloud_user_id,
                                                                        jstring language, jobject listener)
{
    return guarded(env, [&] {
        if (!listener) throw std::invalid_argument("Plugin listener is required");
        jclass cls = env->GetObjectClass(listener);
        const std::array<const char*, Count> names = {"onPageMessage", "onOpenUrl", "onPermissionRequest",
            "onPermissionDenied", "isUiThread", "onAgentEvent", "onMainTask"};
        const std::array<const char*, Count> signatures = {"(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V",
            "(Ljava/lang/String;)V", "(JLjava/lang/String;Ljava/lang/String;)Z", "(Ljava/lang/String;Ljava/lang/String;)V",
            "()Z", "(JLjava/lang/String;)V", "(J)Z"};
        std::array<jmethodID, Count> methods{};
        for (size_t i = 0; i < Count; ++i) {
            methods[i] = env->GetMethodID(cls, names[i], signatures[i]);
            if (!methods[i]) {
                env->ExceptionClear(); env->DeleteLocalRef(cls);
                throw std::runtime_error("PluginNative.Listener contract is incomplete");
            }
        }
        env->DeleteLocalRef(cls);
        auto reference = env->NewGlobalRef(listener);
        if (!reference) throw std::bad_alloc();
        {
            std::lock_guard<std::mutex> lock(g_listener_mutex);
            env->GetJavaVM(&g_vm);
            if (g_listener) env->DeleteGlobalRef(g_listener);
            g_listener = reference;
            g_methods = methods;
        }
        orca::plugins::set_host({[] { return orca::OrcaEngine::instance().preset_bundle(); },
            [lang = str(env, language)] { return lang; }, post_page_message, open_url,
            permission_prompt, permission_notice, is_ui_thread, agent_event, main_task});
        return orca::plugins::start(str(env, cloud_user_id));
    });
}
JNIEXPORT jstring JNICALL Java_app_orcaandroid_plugins_PluginNative_installLocal(JNIEnv* env, jobject, jstring path)
{
    return guarded(env, [&] { return orca::plugins::install_local(str(env, path)); });
}
JNIEXPORT void JNICALL Java_app_orcaandroid_plugins_PluginNative_permissionResult(JNIEnv*, jobject, jlong id, jboolean granted)
{
    try { orca::plugins::permission_result(static_cast<uint64_t>(id), granted == JNI_TRUE); } catch (...) {}
}
JNIEXPORT jstring JNICALL Java_app_orcaandroid_plugins_PluginNative_agentCall(JNIEnv* env, jobject, jstring operation, jstring arguments)
{
    return guarded(env, [&] { return orca::plugins::agents::call(str(env, operation), json::parse(str(env, arguments))); });
}
JNIEXPORT void JNICALL Java_app_orcaandroid_plugins_PluginNative_agentMainTask(JNIEnv*, jobject, jlong task)
{
    try { orca::plugins::agents::run_main_task(static_cast<uint64_t>(task)); } catch (...) {}
}

JNIEXPORT jboolean JNICALL Java_app_orcaandroid_plugins_PluginNative_pageResourceAllowed(JNIEnv* env, jobject, jstring key, jstring url)
{
    try {
        if (orca::plugins::is_ui_thread()) return JNI_FALSE;
        return Slic3r::PluginAuditManager::instance().request_network_permissions(str(env, key), {str(env, url)}) ? JNI_TRUE : JNI_FALSE;
    } catch (...) { return JNI_FALSE; }
}

JNIEXPORT jstring JNICALL Java_app_orcaandroid_plugins_PluginNative_install(JNIEnv *env, jobject, jstring path, jstring uuid, jstring name,
                                                                            jstring version)
{
    return guarded(env, [&] { return orca::plugins::install(str(env, path), str(env, uuid), str(env, name), str(env, version)); });
}

JNIEXPORT jstring JNICALL Java_app_orcaandroid_plugins_PluginNative_remove(JNIEnv *env, jobject, jstring key)
{
    return guarded(env, [&] { return orca::plugins::remove(str(env, key)); });
}

JNIEXPORT jstring JNICALL Java_app_orcaandroid_plugins_PluginNative_list(JNIEnv *env, jobject)
{
    return guarded(env, [&] { return orca::plugins::list(); });
}

JNIEXPORT jstring JNICALL Java_app_orcaandroid_plugins_PluginNative_pageOpen(JNIEnv *env, jobject, jstring key, jstring capability)
{
    return guarded(env, [&] { return orca::plugins::page_open(str(env, key), str(env, capability)); });
}

JNIEXPORT jstring JNICALL Java_app_orcaandroid_plugins_PluginNative_pageMessage(JNIEnv *env, jobject, jstring key, jstring capability,
                                                                                jstring message)
{
    return guarded(env, [&] { return orca::plugins::page_message(str(env, key), str(env, capability), str(env, message)); });
}

JNIEXPORT void JNICALL Java_app_orcaandroid_plugins_PluginNative_pageClose(JNIEnv *env, jobject, jstring key, jstring capability)
{
    try {
        orca::plugins::page_close(str(env, key), str(env, capability));
    } catch (...) {
        // A void export: nothing to report, but an exception must not leave the JNI call.
    }
}

JNIEXPORT jstring JNICALL Java_app_orcaandroid_plugins_PluginNative_configOpen(JNIEnv *env, jobject, jstring key, jstring capability,
                                                                               jstring type)
{
    return guarded(env, [&] { return orca::plugins::config_open(str(env, key), str(env, capability), str(env, type)); });
}

JNIEXPORT jstring JNICALL Java_app_orcaandroid_plugins_PluginNative_configSave(JNIEnv *env, jobject, jstring key, jstring capability,
                                                                               jstring type, jstring config)
{
    return guarded(env, [&] { return orca::plugins::config_save(str(env, key), str(env, capability), str(env, type), str(env, config)); });
}

JNIEXPORT jstring JNICALL Java_app_orcaandroid_plugins_PluginNative_configRestore(JNIEnv *env, jobject, jstring key, jstring capability,
                                                                                  jstring type)
{
    return guarded(env, [&] { return orca::plugins::config_restore(str(env, key), str(env, capability), str(env, type)); });
}

JNIEXPORT jstring JNICALL Java_app_orcaandroid_plugins_PluginNative_runScript(JNIEnv *env, jobject, jstring key, jstring capability)
{
    return guarded(env, [&] { return orca::plugins::run_script(str(env, key), str(env, capability)); });
}

JNIEXPORT jstring JNICALL Java_app_orcaandroid_plugins_PluginNative_postProcess(JNIEnv *env, jobject, jint plate, jstring gcode_path,
                                                                                jstring host, jstring output_name, jstring printer_agent)
{
    return guarded(env, [&]() -> json {
        auto config = orca::OrcaEngine::instance().slice_config(plate);
        if (!config)
            return {{"messages", json::array()}};
        const auto* selected_capabilities = config->opt<Slic3r::ConfigOptionStrings>("slicing_pipeline_plugin");
        if (!selected_capabilities || selected_capabilities->values.empty())
            return {{"messages", json::array()}};
        const auto selected = str(env, printer_agent);
        if (!selected.empty()) {
            const auto agents = orca::plugins::agents::call("list", json::object()).at("agents");
            bool found = false;
            for (const auto& agent : agents) if (agent.at("id").get<std::string>() == selected) found = true;
            if (!found) throw std::invalid_argument("The selected export agent is not loaded");
        }
        // The export owns a snapshot. A later connection selection and any
        // stale printer_agent in the sliced preset cannot change this route.
        Slic3r::DynamicPrintConfig resolved(*config);
        resolved.set_key_value("printer_agent", new Slic3r::ConfigOptionString(selected));
        return orca::plugins::post_process(resolved, str(env, gcode_path), str(env, host), str(env, output_name));
    });
}

} // extern "C"
