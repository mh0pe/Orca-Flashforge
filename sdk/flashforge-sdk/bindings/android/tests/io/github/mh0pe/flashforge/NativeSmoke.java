package io.github.mh0pe.flashforge;

import java.io.PrintStream;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

public final class NativeSmoke {
    private static String request(String operation, String args) {
        return "{\"api_version\":1,\"request_id\":\"jvm-smoke\",\"operation\":\"" + operation + "\",\"args\":" + args + "}";
    }
    private static void emit(String label, String response) {
        System.out.println("{\"label\":\"" + label + "\",\"response\":" + response + "}");
    }
    public static void main(String[] ignored) throws Exception {
        // JSON transport between this fixture and Python is always UTF-8.
        System.setOut(new PrintStream(System.out, true, "UTF-8"));
        System.setErr(new PrintStream(System.err, true, "UTF-8"));
        try (FlashforgeSdk first = new FlashforgeSdk(true); FlashforgeSdk second = new FlashforgeSdk(true)) {
            emit("info", first.dispatch(request("sdk.info", "{}")));
            emit("started", first.dispatch(request("session.start", "{}")));
            emit("second_initial", second.dispatch(request("session.state", "{}")));
            emit("connected", first.dispatch(request("session.connected", "{\"generation\":1}")));
            emit("created", first.dispatch(request("job.create", "{\"generation\":1,\"job_id\":\"job\"}")));
            emit("transferred", first.dispatch(request("job.apply", "{\"generation\":1,\"job_id\":\"job\",\"observation\":{\"kind\":\"transfer_completed\",\"data\":{\"transferred_bytes\":8}}}")));
            emit("cancelled_local", first.dispatch(request("job.apply", "{\"generation\":1,\"job_id\":\"job\",\"observation\":{\"kind\":\"local_cancellation_confirmed\"}}")));
            emit("codec", first.dispatch(request("codec.decode_device_detail", "{\"dialect\":\"lan_http\",\"payload\":{\"printProgress\":0.25,\"printDuration\":0}}")));
            emit("unicode", first.dispatch(request("codec.encode_cloud_local_file_job", "{\"device_id\":\"厂牌/💡\",\"file_name\":\"部件💡.gcode\",\"gcode_tool_count\":0}")));
            emit("malformed", first.dispatch("not JSON"));
            emit("version", first.dispatch("{\"api_version\":2,\"operation\":\"sdk.info\",\"args\":{}}"));
            ExecutorService pool = Executors.newFixedThreadPool(8);
            try {
                List<Callable<String>> work = new ArrayList<>();
                for (int index = 0; index < 32; index++) {
                    final int id = index;
                    work.add(() -> first.dispatch(request("job.create", "{\"generation\":1,\"job_id\":\"parallel-" + id + "\"}")));
                }
                List<Future<String>> results = pool.invokeAll(work);
                for (int index = 0; index < results.size(); index++) { emit("parallel_" + index, results.get(index).get()); }
            } finally { pool.shutdown(); }
            second.close(); second.close();
            if (!second.isClosed()) { throw new AssertionError("close did not invalidate handle"); }
            try {
                second.dispatch(request("sdk.info", "{}"));
                throw new AssertionError("dispatch on closed client succeeded");
            } catch (IllegalStateException expected) {
                System.out.println("{\"label\":\"closed\",\"wrapper_rejected\":true}");
            }
        }
        try (FlashforgeSdk defaultClient = new FlashforgeSdk()) {
            emit("default_info", defaultClient.dispatch(request("sdk.info", "{}")));
        }
    }
}
