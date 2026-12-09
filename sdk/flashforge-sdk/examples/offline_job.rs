//! Runs an offline request/acknowledgement/cancellation flow with synthetic data.
//! No sockets are opened and no printer commands are sent.

use flashforge_sdk::lifecycle::{
    CancellationOutcome, CorrelatedJobEvent, ExecutionState, JobObservation, JobTracker,
    RemoteOutcome, SessionLifecycle,
};
use flashforge_sdk::models::{DeviceId, JobId, PrintOptions};
use flashforge_sdk::protocol::{
    CloudLocalFileJob, decode_connection_status_event, decode_local_job_response,
    encode_cloud_local_file_job,
};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut session = SessionLifecycle::new();
    // Capture identity before a transport can invoke an immediate callback.
    let generation = session.start()?;
    session.connected(generation)?;
    let local_job_id = JobId::new("fixture-local-operation-1")?;
    let mut tracker = JobTracker::new(generation, local_job_id.clone());

    let request = CloudLocalFileJob {
        device_id: DeviceId::new("fixture-printer-1")?,
        file_name: "fixture.gcode".to_owned(),
        options: PrintOptions::default(),
        gcode_tool_count: 1,
        material_mappings: Vec::new(),
    };
    let body = encode_cloud_local_file_job(&request)?;
    println!(
        "Cloud HTTP JSON, prepared offline: {}",
        String::from_utf8(body)?
    );

    // A future HTTP adapter supplies this response after a real request. This
    // example uses a fixture and does not submit the prepared body anywhere.
    let acknowledgement = decode_local_job_response(
        br#"{"code":0,"data":{"jobID":"fixture-remote-job-1","thumbPath":"fixture.png"}}"#,
    )?;
    tracker.apply(CorrelatedJobEvent {
        generation,
        job_id: local_job_id.clone(),
        observation: JobObservation::RemoteAcknowledged {
            remote_job_id: Some(acknowledgement.job_id),
        },
    })?;
    assert_eq!(tracker.snapshot().execution, ExecutionState::Unknown);

    let telemetry = decode_connection_status_event(
        br#"{"payload":{"data":{"deviceID":"fixture-printer-1","status":"ready","progress":0,"cumulativePrintTime":2.5}}}"#,
    )?;
    assert_eq!(telemetry.reported_cumulative_print_seconds, None);

    for observation in [
        JobObservation::CancellationRequested,
        JobObservation::LocalCancellationConfirmed,
    ] {
        tracker.apply(CorrelatedJobEvent {
            generation,
            job_id: local_job_id.clone(),
            observation,
        })?;
    }
    assert_eq!(tracker.snapshot().remote_outcome(), RemoteOutcome::Unknown);
    assert_eq!(
        tracker.snapshot().cancellation_outcome(),
        CancellationOutcome::LocalStoppedRemoteUnknown,
    );

    // The host must stop its transport and drain callbacks before asserting
    // quiescence. No workers exist in this offline example.
    session.request_stop(generation)?;
    session.mark_quiescent(generation)?;
    session.close(generation)?;
    let replacement_generation = session.start()?;
    assert_ne!(replacement_generation, generation);
    let late_event = CorrelatedJobEvent {
        generation, // Keep the identity captured before I/O, never the new one.
        job_id: local_job_id,
        observation: JobObservation::ExecutionObserved(ExecutionState::Completed),
    };
    if session.accepts_events(late_event.generation) {
        tracker.apply(late_event)?;
    }
    assert_eq!(tracker.snapshot().remote_outcome(), RemoteOutcome::Unknown);

    println!(
        "Final observed job state: {}",
        serde_json::to_string_pretty(tracker.snapshot())?
    );
    println!("Late event from the old session was ignored.");
    session.request_stop(replacement_generation)?;
    session.mark_quiescent(replacement_generation)?;
    session.close(replacement_generation)?;
    Ok(())
}
