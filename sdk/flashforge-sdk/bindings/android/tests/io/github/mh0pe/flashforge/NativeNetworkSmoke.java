// SPDX-License-Identifier: AGPL-3.0-only
package io.github.mh0pe.flashforge;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

/** Loopback HTTP tests using the real JNI library, with no Android framework dependency. */
public final class NativeNetworkSmoke {
    private static String request(FlashforgeSdk client, String operation, String arguments) {
        return client.dispatch("{\"api_version\":1,\"operation\":\"" + operation + "\",\"args\":" + arguments + "}");
    }
    private static void emit(String label, String response) {
        System.out.println("{\"label\":\"" + label + "\",\"response\":" + response + "}");
        System.out.flush();
    }
    public static void main(String[] args) throws Exception {
        // JSON transport between this fixture and Python is always UTF-8.
        System.setOut(new PrintStream(System.out, true, "UTF-8"));
        System.setErr(new PrintStream(System.err, true, "UTF-8"));
        if (args.length != 1 || !args[0].matches("http://127\\.0\\.0\\.1:[0-9]+")) {
            throw new IllegalArgumentException("an ephemeral loopback fixture URL is required");
        }
        String base = args[0];
        ExecutorService executor = Executors.newSingleThreadExecutor();
        try (FlashforgeSdk client = new FlashforgeSdk()) {
            emit("info", request(client, "sdk.info", "{}"));
            emit("plaintext_denied", request(client, "http.open", "{\"id\":\"denied\",\"base_url\":\"" + base + "\"}"));
            emit("opened", request(client, "http.open", "{\"id\":\"local\",\"base_url\":\"" + base + "\",\"options\":{\"allow_plaintext\":true,\"request_timeout_ms\":10000,\"read_timeout_ms\":10000}}"));
            for (String id : new String[]{"get", "post", "detail", "slow"}) {
                emit("created_" + id, request(client, "operation.create", "{\"id\":\"" + id + "\"}"));
            }
            emit("get", request(client, "http.get_json", "{\"client_id\":\"local\",\"operation_id\":\"get\",\"route\":\"/json\"}"));
            emit("post", request(client, "http.post_json", "{\"client_id\":\"local\",\"operation_id\":\"post\",\"route\":\"/echo\",\"body\":{\"name\":\"部件💡\",\"count\":3}}"));
            emit("detail", request(client, "http.lan_detail", "{\"client_id\":\"local\",\"operation_id\":\"detail\",\"serial_number\":\"fixture-serial\",\"check_code\":\"fixture-check\"}"));
            Future<String> pending = executor.submit(() -> request(client, "http.get_json", "{\"client_id\":\"local\",\"operation_id\":\"slow\",\"route\":\"/slow\"}"));
            System.out.println("{\"label\":\"waiting_slow\"}");
            System.out.flush();
            // The Python fixture signals only after response headers and a partial body arrived.
            String signal = new BufferedReader(new InputStreamReader(System.in, "UTF-8")).readLine();
            if (!"cancel".equals(signal)) { throw new IllegalStateException("missing fixture cancellation signal"); }
            emit("cancel_requested", request(client, "operation.cancel", "{\"id\":\"slow\"}"));
            emit("cancelled", pending.get(5, TimeUnit.SECONDS));
            emit("finished", request(client, "operation.status", "{\"id\":\"slow\"}"));
            emit("reuse", request(client, "http.get_json", "{\"client_id\":\"local\",\"operation_id\":\"get\",\"route\":\"/json\"}"));
            emit("removed", request(client, "operation.remove", "{\"id\":\"slow\"}"));
            emit("closed", request(client, "http.close", "{\"id\":\"local\"}"));
        } finally {
            executor.shutdownNow();
            if (!executor.awaitTermination(5, TimeUnit.SECONDS)) {
                throw new IllegalStateException("native request executor did not stop");
            }
        }
    }
}
