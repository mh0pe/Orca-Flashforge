// Declarations copied verbatim from the public production WebView.cpp.
#include <gtk/gtk.h>
#include <wx/webview.h>
#define WEBKIT_API
struct WebKitWebView;
struct WebKitJavascriptResult;
extern "C" {
WEBKIT_API void
webkit_web_view_run_javascript                       (WebKitWebView             *web_view,
                                                      const gchar               *script,
                                                      GCancellable              *cancellable,
                                                      GAsyncReadyCallback       callback,
                                                      gpointer                  user_data);
WEBKIT_API WebKitJavascriptResult *
webkit_web_view_run_javascript_finish                (WebKitWebView             *web_view,
                                                      GAsyncResult              *result,
						      GError                    **error);
WEBKIT_API void
webkit_javascript_result_unref              (WebKitJavascriptResult *js_result);
}
namespace {
auto* volatile run_script = &webkit_web_view_run_javascript;
auto* volatile finish_script = &webkit_web_view_run_javascript_finish;
auto* volatile release_result = &webkit_javascript_result_unref;
auto* volatile wx_backend = &wxWebView::IsBackendAvailable;
}
bool webview_symbols_linked()
{
    return run_script && finish_script && release_result && wx_backend;
}
