//! CPython adapter for the common versioned Rust bridge.
use flashforge_sdk_bridge::{API_VERSION, Bridge};
use pyo3::exceptions::PyRuntimeError;
use pyo3::prelude::*;
use std::sync::Arc;

/// Independently owned, thread-safe SDK client. Calls release the GIL.
#[pyclass(frozen, module = "flashforge_sdk_native")]
struct Client {
    inner: Arc<Bridge>,
}

#[pymethods]
impl Client {
    #[new]
    #[pyo3(signature = (offline = false))]
    fn new(py: Python<'_>, offline: bool) -> PyResult<Self> {
        py.detach(move || {
            let bridge = if offline {
                Ok(Bridge::offline())
            } else {
                Bridge::new()
            };
            bridge
                .map(|inner| Self {
                    inner: Arc::new(inner),
                })
                .map_err(|error| PyRuntimeError::new_err(error.to_string()))
        })
    }

    /// Execute one API-versioned JSON request and return its JSON response.
    fn dispatch(&self, py: Python<'_>, request: String) -> String {
        py.detach(|| self.inner.dispatch(&request))
    }

    /// Stop admission and cancel/close resources owned by this client.
    fn close(&self, py: Python<'_>) -> PyResult<()> {
        py.detach(|| self.inner.close())
            .map_err(|error| PyRuntimeError::new_err(error.to_string()))
    }

    #[getter]
    fn closed(&self) -> bool {
        self.inner.is_closed()
    }

    fn __enter__(slf: PyRef<'_, Self>) -> PyResult<PyRef<'_, Self>> {
        if slf.inner.is_closed() {
            Err(PyRuntimeError::new_err("client is closed"))
        } else {
            Ok(slf)
        }
    }

    fn __exit__(
        &self,
        py: Python<'_>,
        _exc_type: &Bound<'_, PyAny>,
        _exc_value: &Bound<'_, PyAny>,
        _traceback: &Bound<'_, PyAny>,
    ) -> PyResult<()> {
        self.close(py)
    }
}

#[pymodule]
fn flashforge_sdk_native(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add("API_VERSION", API_VERSION)?;
    module.add("__version__", env!("CARGO_PKG_VERSION"))?;
    module.add_class::<Client>()?;
    Ok(())
}
