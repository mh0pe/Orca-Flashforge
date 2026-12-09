// SPDX-License-Identifier: AGPL-3.0-only
package io.github.mh0pe.flashforge;

import java.io.PrintStream;

/** Runs the existing JNI contracts inside Android ART, without pretending to install an app. */
public final class AndroidRuntimeSmoke {
    private static String quote(String value) {
        StringBuilder result = new StringBuilder("\"");
        for (int index = 0; index < value.length(); index++) {
            char ch = value.charAt(index);
            if (ch == '\\' || ch == '"') {
                result.append('\\').append(ch);
            } else if (ch < 0x20) {
                result.append(String.format("\\u%04x", (int) ch));
            } else {
                result.append(ch);
            }
        }
        return result.append('"').toString();
    }

    public static void main(String[] args) throws Exception {
        System.setOut(new PrintStream(System.out, true, "UTF-8"));
        System.setErr(new PrintStream(System.err, true, "UTF-8"));
        if (args.length == 0 || !(args[0].equals("offline") || args[0].equals("network"))) {
            throw new IllegalArgumentException("offline or network mode is required");
        }
        int sdk = Class.forName("android.os.Build$VERSION").getField("SDK_INT").getInt(null);
        String[] abis = (String[]) Class.forName("android.os.Build").getField("SUPPORTED_ABIS").get(null);
        int pid = ((Integer) Class.forName("android.os.Process").getMethod("myPid").invoke(null)).intValue();
        String vmName = System.getProperty("java.vm.name", "");
        if (sdk < 26 || !vmName.toLowerCase(java.util.Locale.ROOT).contains("dalvik")) {
            throw new AssertionError("this qualification requires Android ART at API 26 or newer");
        }
        System.out.println("{\"label\":\"android_runtime\",\"sdk_int\":" + sdk
            + ",\"pid\":" + pid + ",\"abis\":" + quote(String.join(",", abis))
            + ",\"vm_name\":" + quote(vmName)
            + ",\"vm_version\":" + quote(System.getProperty("java.vm.version", ""))
            + ",\"runtime_name\":" + quote(System.getProperty("java.runtime.name", "")) + "}");
        // An abandoned adb client cannot leave this test process running forever.
        Thread deadline = new Thread(() -> {
            try {
                Thread.sleep(60000);
                System.err.println("Android JNI qualification exceeded its process deadline");
                System.exit(124);
            } catch (InterruptedException ignored) {
                Thread.currentThread().interrupt();
            }
        }, "flashforge-test-deadline");
        deadline.setDaemon(true);
        deadline.start();
        if (args[0].equals("offline") && args.length == 1) {
            NativeSmoke.main(new String[0]);
        } else if (args[0].equals("network") && args.length == 2) {
            NativeNetworkSmoke.main(new String[]{args[1]});
        } else {
            throw new IllegalArgumentException("unexpected qualification arguments");
        }
    }
}
