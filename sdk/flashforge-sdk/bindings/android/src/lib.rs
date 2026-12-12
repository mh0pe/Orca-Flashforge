//! JNI entry points. Opaque integer handles own `Arc<Bridge>`, never raw Rust pointers.
//! jni::EnvUnowned::with_env catches panics before they can cross the native ABI.
#![deny(unsafe_op_in_unsafe_fn)]

use flashforge_sdk_bridge::{Bridge, BridgeError};
use jni::EnvUnowned;
use jni::errors::ThrowRuntimeExAndDefault;
use jni::objects::{JClass, JString};
use jni::sys::{jboolean, jlong};
use std::collections::HashMap;
use std::sync::atomic::{AtomicI64, Ordering};
use std::sync::{Arc, Mutex, OnceLock};

#[derive(Debug)]
enum NativeError {
    Bridge(BridgeError),
    Jni(jni::errors::Error),
}
impl std::fmt::Display for NativeError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Bridge(error) => error.fmt(f),
            Self::Jni(error) => error.fmt(f),
        }
    }
}
impl std::error::Error for NativeError {}
impl From<BridgeError> for NativeError {
    fn from(value: BridgeError) -> Self {
        Self::Bridge(value)
    }
}
impl From<jni::errors::Error> for NativeError {
    fn from(value: jni::errors::Error) -> Self {
        Self::Jni(value)
    }
}
type Clients = HashMap<jlong, Arc<Bridge>>;
static CLIENTS: OnceLock<Mutex<Clients>> = OnceLock::new();
static NEXT_HANDLE: AtomicI64 = AtomicI64::new(1);
const MAX_CLIENTS: usize = 256;
fn next_handle() -> Result<jlong, BridgeError> {
    let mut current = NEXT_HANDLE.load(Ordering::Relaxed);
    loop {
        let next = current
            .checked_add(1)
            .ok_or_else(|| BridgeError::new("state_capacity", "native handle counter exhausted"))?;
        match NEXT_HANDLE.compare_exchange_weak(current, next, Ordering::Relaxed, Ordering::Relaxed)
        {
            Ok(_) => return Ok(current),
            Err(observed) => current = observed,
        }
    }
}
fn clients() -> &'static Mutex<Clients> {
    CLIENTS.get_or_init(|| Mutex::new(HashMap::new()))
}
fn state_error() -> BridgeError {
    BridgeError::new("state_unavailable", "native client registry is poisoned")
}
fn lookup(handle: jlong) -> Result<Arc<Bridge>, BridgeError> {
    clients()
        .lock()
        .map_err(|_| state_error())?
        .get(&handle)
        .cloned()
        .ok_or_else(|| {
            BridgeError::new(
                "invalid_handle",
                "native client handle is closed or invalid",
            )
        })
}

// SAFETY: exported name/signature match FlashforgeSdk.nativeCreate(boolean):long.
#[unsafe(no_mangle)]
#[allow(non_snake_case)]
pub extern "system" fn Java_io_github_mh0pe_flashforge_FlashforgeSdk_nativeCreate<'caller>(
    mut env: EnvUnowned<'caller>,
    _class: JClass<'caller>,
    offline: jboolean,
) -> jlong {
    env.with_env(|_| -> Result<jlong, NativeError> {
        let bridge = if offline {
            Bridge::offline()
        } else {
            Bridge::new()?
        };
        let handle = next_handle()?;
        let mut registry = clients().lock().map_err(|_| state_error())?;
        if registry.len() >= MAX_CLIENTS {
            return Err(BridgeError::new("state_capacity", "too many open native clients").into());
        }
        registry.insert(handle, Arc::new(bridge));
        Ok(handle)
    })
    .resolve::<ThrowRuntimeExAndDefault>()
}

// SAFETY: exported name/signature match nativeDispatch(long,String):String.
#[unsafe(no_mangle)]
#[allow(non_snake_case)]
pub extern "system" fn Java_io_github_mh0pe_flashforge_FlashforgeSdk_nativeDispatch<'caller>(
    mut env: EnvUnowned<'caller>,
    _class: JClass<'caller>,
    handle: jlong,
    request: JString<'caller>,
) -> JString<'caller> {
    env.with_env(|env| -> Result<JString<'_>, NativeError> {
        let client = lookup(handle)?;
        let request = request.try_to_string(env)?;
        // The registry lock was released before dispatch. Other threads can cancel/close.
        let result = client.dispatch(&request);
        Ok(JString::from_str(env, result)?)
    })
    .resolve::<ThrowRuntimeExAndDefault>()
}

// SAFETY: exported name/signature match nativeClose(long):void.
#[unsafe(no_mangle)]
#[allow(non_snake_case)]
pub extern "system" fn Java_io_github_mh0pe_flashforge_FlashforgeSdk_nativeClose<'caller>(
    mut env: EnvUnowned<'caller>,
    _class: JClass<'caller>,
    handle: jlong,
) {
    env.with_env(|_| -> Result<(), NativeError> {
        let client = clients()
            .lock()
            .map_err(|_| state_error())?
            .remove(&handle)
            .ok_or_else(|| {
                BridgeError::new(
                    "invalid_handle",
                    "native client handle is closed or invalid",
                )
            })?;
        // In-flight dispatch owns another Arc and remains memory-safe while close cancels it.
        client.close()?;
        Ok(())
    })
    .resolve::<ThrowRuntimeExAndDefault>()
}
