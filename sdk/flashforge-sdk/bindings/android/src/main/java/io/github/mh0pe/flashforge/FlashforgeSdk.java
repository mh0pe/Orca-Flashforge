// SPDX-License-Identifier: AGPL-3.0-only
package io.github.mh0pe.flashforge;

import java.util.Objects;
import java.util.concurrent.atomic.AtomicLong;

/** Thread-safe native SDK client, usable directly from Java or Kotlin.
 * Close it from the host's owning lifecycle. Dispatch may block and belongs off the UI thread.
 * Calls intentionally do not hold a Java monitor so another thread can cancel an operation.
 */
public final class FlashforgeSdk implements AutoCloseable {
    static { System.loadLibrary("flashforge_sdk_jni"); }
    public static final int API_VERSION = 1;
    // The Rust bridge enforces its 2 MiB ordinary-operation limit and the
    // bounded 4 MiB saved-device import allowance after UTF-8 conversion.
    private static final int MAX_REQUEST_CHARACTERS = 4 * 1024 * 1024;
    private final AtomicLong handle;
    private RuntimeException closeFailure;

    public FlashforgeSdk() { this(false); }
    public FlashforgeSdk(boolean offline) { handle = new AtomicLong(nativeCreate(offline)); }

    public String dispatch(String request) {
        Objects.requireNonNull(request, "request");
        if (request.length() > MAX_REQUEST_CHARACTERS) {
            throw new IllegalArgumentException("request exceeds the bridge document limit");
        }
        long current = handle.get();
        if (current == 0) { throw new IllegalStateException("client is closed"); }
        return nativeDispatch(current, request);
    }

    public boolean isClosed() { return handle.get() == 0; }

    @Override public synchronized void close() {
        if (closeFailure != null) { throw closeFailure; }
        long current = handle.getAndSet(0);
        if (current != 0) {
            try { nativeClose(current); }
            catch (RuntimeException error) { closeFailure = error; throw error; }
        }
    }

    private static native long nativeCreate(boolean offline);
    private static native String nativeDispatch(long handle, String request);
    private static native void nativeClose(long handle);
}
