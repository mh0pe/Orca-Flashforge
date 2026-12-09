//! Deterministic session and job bookkeeping, independent of a runtime.
//!
//! These reducers record observations. They do not open sockets, stop workers,
//! establish callback quiescence, or infer physical printing from an upload.

use crate::models::{Fraction, JobId};
use serde::{Deserialize, Serialize};
use std::num::NonZeroU64;
use thiserror::Error;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(transparent)]
pub struct SessionGeneration(NonZeroU64);

impl SessionGeneration {
    pub fn new(value: u64) -> Result<Self, LifecycleError> {
        NonZeroU64::new(value)
            .map(Self)
            .ok_or(LifecycleError::ZeroGeneration)
    }

    pub const fn get(self) -> u64 {
        self.0.get()
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum SessionPhase {
    #[default]
    Closed,
    Starting,
    Active,
    Stopping,
    Quiescent,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ApplyOutcome {
    Applied,
    Unchanged,
    IgnoredStaleSession,
    IgnoredOtherJob,
    IgnoredOutOfOrder,
}

#[derive(Clone, Debug, Error, PartialEq, Eq)]
pub enum LifecycleError {
    #[error("a session generation must be nonzero")]
    ZeroGeneration,
    #[error("session generation counter exhausted")]
    GenerationExhausted,
    #[error("invalid session transition from {from:?} to {to:?}")]
    InvalidSessionTransition {
        from: SessionPhase,
        to: SessionPhase,
    },
    #[error("transferred bytes {transferred_bytes} exceed total {total_bytes}")]
    TransferExceedsTotal {
        transferred_bytes: u64,
        total_bytes: u64,
    },
    #[error("the known transfer total changed from {previous} to {received}")]
    TransferTotalChanged { previous: u64, received: u64 },
    #[error("completion reports {received} bytes but the expected total is {expected}")]
    IncompleteTransfer { expected: u64, received: u64 },
    #[error("an observation attempts to extend an already completed transfer")]
    TransferAlreadyComplete,
    #[error("the correlated job's remote identifier changed")]
    RemoteJobIdChanged,
    #[error("conflicting terminal execution observations: {previous:?} and {received:?}")]
    ConflictingExecution {
        previous: ExecutionState,
        received: ExecutionState,
    },
}

/// Session identity is installed before a transport may invoke callbacks.
#[derive(Debug, Default)]
pub struct SessionLifecycle {
    last_generation: u64,
    generation: Option<SessionGeneration>,
    phase: SessionPhase,
}

impl SessionLifecycle {
    pub fn new() -> Self {
        Self::default()
    }

    pub const fn phase(&self) -> SessionPhase {
        self.phase
    }

    pub const fn generation(&self) -> Option<SessionGeneration> {
        self.generation
    }

    /// Call before transport creation, including transports that callback immediately.
    pub fn start(&mut self) -> Result<SessionGeneration, LifecycleError> {
        if self.phase != SessionPhase::Closed {
            return Err(self.invalid_transition(SessionPhase::Starting));
        }
        let next = self
            .last_generation
            .checked_add(1)
            .ok_or(LifecycleError::GenerationExhausted)?;
        let generation = SessionGeneration::new(next)?;
        self.last_generation = next;
        self.generation = Some(generation);
        self.phase = SessionPhase::Starting;
        Ok(generation)
    }

    pub fn connected(
        &mut self,
        generation: SessionGeneration,
    ) -> Result<ApplyOutcome, LifecycleError> {
        if self.generation != Some(generation) {
            return Ok(ApplyOutcome::IgnoredStaleSession);
        }
        match self.phase {
            SessionPhase::Starting => {
                self.phase = SessionPhase::Active;
                Ok(ApplyOutcome::Applied)
            }
            SessionPhase::Active => Ok(ApplyOutcome::Unchanged),
            _ => Err(self.invalid_transition(SessionPhase::Active)),
        }
    }

    /// Stops admission of new operations and user-facing event delivery.
    /// The transport must still stop and drain its own pending work.
    pub fn request_stop(
        &mut self,
        generation: SessionGeneration,
    ) -> Result<ApplyOutcome, LifecycleError> {
        if self.generation != Some(generation) {
            return Ok(ApplyOutcome::IgnoredStaleSession);
        }
        match self.phase {
            SessionPhase::Starting | SessionPhase::Active => {
                self.phase = SessionPhase::Stopping;
                Ok(ApplyOutcome::Applied)
            }
            _ => Ok(ApplyOutcome::Unchanged),
        }
    }

    /// Records the host's assertion that workers and callbacks have drained.
    /// This function performs no join or synchronization on the host's behalf.
    pub fn mark_quiescent(
        &mut self,
        generation: SessionGeneration,
    ) -> Result<ApplyOutcome, LifecycleError> {
        if self.generation != Some(generation) {
            return Ok(ApplyOutcome::IgnoredStaleSession);
        }
        match self.phase {
            SessionPhase::Stopping => {
                self.phase = SessionPhase::Quiescent;
                Ok(ApplyOutcome::Applied)
            }
            SessionPhase::Quiescent => Ok(ApplyOutcome::Unchanged),
            _ => Err(self.invalid_transition(SessionPhase::Quiescent)),
        }
    }

    pub fn close(&mut self, generation: SessionGeneration) -> Result<ApplyOutcome, LifecycleError> {
        if self.generation != Some(generation) {
            return Ok(ApplyOutcome::IgnoredStaleSession);
        }
        match self.phase {
            SessionPhase::Quiescent => {
                self.phase = SessionPhase::Closed;
                Ok(ApplyOutcome::Applied)
            }
            SessionPhase::Closed => Ok(ApplyOutcome::Unchanged),
            _ => Err(self.invalid_transition(SessionPhase::Closed)),
        }
    }

    pub fn accepts_events(&self, generation: SessionGeneration) -> bool {
        self.generation == Some(generation)
            && matches!(self.phase, SessionPhase::Starting | SessionPhase::Active)
    }

    pub fn accepts_operations(&self, generation: SessionGeneration) -> bool {
        self.generation == Some(generation) && self.phase == SessionPhase::Active
    }

    fn invalid_transition(&self, to: SessionPhase) -> LifecycleError {
        LifecycleError::InvalidSessionTransition {
            from: self.phase,
            to,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(try_from = "TransferProgressRepr", into = "TransferProgressRepr")]
pub struct TransferProgress {
    transferred_bytes: u64,
    total_bytes: Option<u64>,
}

#[derive(Serialize, Deserialize)]
struct TransferProgressRepr {
    transferred_bytes: u64,
    total_bytes: Option<u64>,
}

impl TransferProgress {
    pub fn new(transferred_bytes: u64, total_bytes: Option<u64>) -> Result<Self, LifecycleError> {
        if let Some(total_bytes) = total_bytes {
            if transferred_bytes > total_bytes {
                return Err(LifecycleError::TransferExceedsTotal {
                    transferred_bytes,
                    total_bytes,
                });
            }
        }
        Ok(Self {
            transferred_bytes,
            total_bytes,
        })
    }

    pub const fn transferred_bytes(self) -> u64 {
        self.transferred_bytes
    }

    pub const fn total_bytes(self) -> Option<u64> {
        self.total_bytes
    }

    /// Unknown and zero totals have no measurable fraction.
    pub fn fraction(self) -> Option<Fraction> {
        self.total_bytes
            .filter(|total| *total != 0)
            .and_then(|total| Fraction::new(self.transferred_bytes as f64 / total as f64).ok())
    }
}

impl TryFrom<TransferProgressRepr> for TransferProgress {
    type Error = LifecycleError;
    fn try_from(value: TransferProgressRepr) -> Result<Self, Self::Error> {
        Self::new(value.transferred_bytes, value.total_bytes)
    }
}

impl From<TransferProgress> for TransferProgressRepr {
    fn from(value: TransferProgress) -> Self {
        Self {
            transferred_bytes: value.transferred_bytes,
            total_bytes: value.total_bytes,
        }
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ExecutionState {
    #[default]
    Unknown,
    Printing,
    Paused,
    Completed,
    Cancelled,
    Failed,
}

impl ExecutionState {
    pub const fn is_terminal(self) -> bool {
        matches!(self, Self::Completed | Self::Cancelled | Self::Failed)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum RemoteOutcome {
    Unknown,
    Completed,
    Cancelled,
    Failed,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum CancellationOutcome {
    NotRequested,
    RequestedRemoteUnknown,
    LocalStoppedRemoteUnknown,
    RemoteCancelled,
    RemoteCompleted,
    RemoteFailed,
}

/// Observations have independent dimensions because delivery may be reordered.
#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "kind", content = "data", rename_all = "snake_case")]
pub enum JobObservation {
    TransferProgress(TransferProgress),
    TransferCompleted { transferred_bytes: u64 },
    LocallyAccepted,
    RemoteAcknowledged { remote_job_id: Option<JobId> },
    JobAdmitted,
    ExecutionObserved(ExecutionState),
    CancellationRequested,
    LocalCancellationConfirmed,
    RemoteCancellationConfirmed,
    TransportFailed { message: String },
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize, Deserialize)]
pub struct CorrelatedJobEvent {
    pub generation: SessionGeneration,
    pub job_id: JobId,
    pub observation: JobObservation,
}

/// Readable state. The tracker is its only mutable owner.
#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct JobSnapshot {
    pub generation: SessionGeneration,
    pub job_id: JobId,
    pub transfer: Option<TransferProgress>,
    pub transfer_completed: bool,
    pub locally_accepted: bool,
    pub remote_acknowledged: bool,
    pub remote_job_id: Option<JobId>,
    pub admitted: bool,
    /// Latest explicit execution observation, not a guarantee of current connectivity.
    pub execution: ExecutionState,
    pub cancellation_requested: bool,
    pub local_cancellation_confirmed: bool,
    pub remote_cancellation_confirmed: bool,
    pub transport_failure: Option<String>,
}

impl JobSnapshot {
    pub const fn remote_outcome(&self) -> RemoteOutcome {
        match self.execution {
            ExecutionState::Completed => RemoteOutcome::Completed,
            ExecutionState::Cancelled => RemoteOutcome::Cancelled,
            ExecutionState::Failed => RemoteOutcome::Failed,
            _ => RemoteOutcome::Unknown,
        }
    }

    pub const fn cancellation_outcome(&self) -> CancellationOutcome {
        if self.remote_cancellation_confirmed {
            return CancellationOutcome::RemoteCancelled;
        }
        if !self.cancellation_requested && !self.local_cancellation_confirmed {
            return CancellationOutcome::NotRequested;
        }
        match self.remote_outcome() {
            RemoteOutcome::Completed => CancellationOutcome::RemoteCompleted,
            RemoteOutcome::Cancelled => CancellationOutcome::RemoteCancelled,
            RemoteOutcome::Failed => CancellationOutcome::RemoteFailed,
            RemoteOutcome::Unknown if self.local_cancellation_confirmed => {
                CancellationOutcome::LocalStoppedRemoteUnknown
            }
            RemoteOutcome::Unknown => CancellationOutcome::RequestedRemoteUnknown,
        }
    }
}

#[derive(Clone, Debug)]
pub struct JobTracker {
    snapshot: JobSnapshot,
}

impl JobTracker {
    pub fn new(generation: SessionGeneration, job_id: JobId) -> Self {
        Self {
            snapshot: JobSnapshot {
                generation,
                job_id,
                transfer: None,
                transfer_completed: false,
                locally_accepted: false,
                remote_acknowledged: false,
                remote_job_id: None,
                admitted: false,
                execution: ExecutionState::Unknown,
                cancellation_requested: false,
                local_cancellation_confirmed: false,
                remote_cancellation_confirmed: false,
                transport_failure: None,
            },
        }
    }

    pub fn snapshot(&self) -> &JobSnapshot {
        &self.snapshot
    }

    /// Invalid observations leave the entire snapshot unchanged.
    pub fn apply(&mut self, event: CorrelatedJobEvent) -> Result<ApplyOutcome, LifecycleError> {
        if event.generation != self.snapshot.generation {
            return Ok(ApplyOutcome::IgnoredStaleSession);
        }
        if event.job_id != self.snapshot.job_id {
            return Ok(ApplyOutcome::IgnoredOtherJob);
        }

        let mut next = self.snapshot.clone();
        match event.observation {
            JobObservation::TransferProgress(progress) => {
                if let Some(previous) = next.transfer {
                    if progress.transferred_bytes < previous.transferred_bytes {
                        return Ok(ApplyOutcome::IgnoredOutOfOrder);
                    }
                    if next.transfer_completed
                        && progress.transferred_bytes > previous.transferred_bytes
                    {
                        return Err(LifecycleError::TransferAlreadyComplete);
                    }
                    if let (Some(previous), Some(received)) =
                        (previous.total_bytes, progress.total_bytes)
                    {
                        if previous != received {
                            return Err(LifecycleError::TransferTotalChanged {
                                previous,
                                received,
                            });
                        }
                    }
                    next.transfer = Some(TransferProgress::new(
                        progress.transferred_bytes,
                        previous.total_bytes.or(progress.total_bytes),
                    )?);
                } else {
                    next.transfer = Some(progress);
                }
            }
            JobObservation::TransferCompleted { transferred_bytes } => {
                if let Some(previous) = next.transfer {
                    if let Some(expected) = previous.total_bytes {
                        if expected != transferred_bytes {
                            return Err(LifecycleError::IncompleteTransfer {
                                expected,
                                received: transferred_bytes,
                            });
                        }
                    } else if transferred_bytes < previous.transferred_bytes {
                        return Err(LifecycleError::IncompleteTransfer {
                            expected: previous.transferred_bytes,
                            received: transferred_bytes,
                        });
                    }
                }
                next.transfer = Some(TransferProgress::new(
                    transferred_bytes,
                    Some(transferred_bytes),
                )?);
                next.transfer_completed = true;
            }
            JobObservation::LocallyAccepted => next.locally_accepted = true,
            JobObservation::RemoteAcknowledged { remote_job_id } => {
                if let Some(received) = remote_job_id {
                    if let Some(previous) = &next.remote_job_id {
                        if previous != &received {
                            return Err(LifecycleError::RemoteJobIdChanged);
                        }
                    }
                    next.remote_job_id = Some(received);
                }
                next.remote_acknowledged = true;
            }
            JobObservation::JobAdmitted => next.admitted = true,
            JobObservation::ExecutionObserved(received) => {
                if next.execution.is_terminal() && received != next.execution {
                    if received.is_terminal() {
                        return Err(LifecycleError::ConflictingExecution {
                            previous: next.execution,
                            received,
                        });
                    }
                    return Ok(ApplyOutcome::IgnoredOutOfOrder);
                }
                if received == ExecutionState::Unknown && next.execution != ExecutionState::Unknown
                {
                    return Ok(ApplyOutcome::IgnoredOutOfOrder);
                }
                next.execution = received;
                if received == ExecutionState::Cancelled {
                    next.remote_cancellation_confirmed = true;
                }
            }
            JobObservation::CancellationRequested => next.cancellation_requested = true,
            JobObservation::LocalCancellationConfirmed => {
                next.local_cancellation_confirmed = true;
            }
            JobObservation::RemoteCancellationConfirmed => {
                if next.execution.is_terminal() && next.execution != ExecutionState::Cancelled {
                    return Err(LifecycleError::ConflictingExecution {
                        previous: next.execution,
                        received: ExecutionState::Cancelled,
                    });
                }
                next.remote_cancellation_confirmed = true;
                next.execution = ExecutionState::Cancelled;
            }
            JobObservation::TransportFailed { message } => {
                next.transport_failure = Some(message);
            }
        }
        if next == self.snapshot {
            Ok(ApplyOutcome::Unchanged)
        } else {
            self.snapshot = next;
            Ok(ApplyOutcome::Applied)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tracker() -> JobTracker {
        JobTracker::new(
            SessionGeneration::new(1).unwrap(),
            JobId::new("local-1").unwrap(),
        )
    }

    fn event(observation: JobObservation) -> CorrelatedJobEvent {
        CorrelatedJobEvent {
            generation: SessionGeneration::new(1).unwrap(),
            job_id: JobId::new("local-1").unwrap(),
            observation,
        }
    }

    #[test]
    fn identity_exists_before_immediate_connection_callbacks() {
        let mut session = SessionLifecycle::new();
        let generation = session.start().unwrap();
        assert!(session.accepts_events(generation));
        assert!(!session.accepts_operations(generation));
        session.connected(generation).unwrap();
        assert!(session.accepts_operations(generation));
    }

    #[test]
    fn stopping_quiescence_and_close_are_distinct() {
        let mut session = SessionLifecycle::new();
        let generation = session.start().unwrap();
        assert!(session.close(generation).is_err());
        session.request_stop(generation).unwrap();
        assert!(!session.accepts_events(generation));
        assert!(session.close(generation).is_err());
        assert!(session.start().is_err());
        session.mark_quiescent(generation).unwrap();
        session.close(generation).unwrap();
        assert_eq!(session.phase(), SessionPhase::Closed);
    }

    #[test]
    fn old_session_callbacks_cannot_change_replacement_session() {
        let mut session = SessionLifecycle::new();
        let old = session.start().unwrap();
        session.request_stop(old).unwrap();
        session.mark_quiescent(old).unwrap();
        session.close(old).unwrap();
        let new = session.start().unwrap();
        assert!(new.get() > old.get());
        assert_eq!(
            session.connected(old).unwrap(),
            ApplyOutcome::IgnoredStaleSession
        );
        assert_eq!(session.phase(), SessionPhase::Starting);
        assert!(session.accepts_events(new));
        assert!(!session.accepts_events(old));
    }

    #[test]
    fn generation_exhaustion_never_reuses_an_identity() {
        let mut session = SessionLifecycle {
            last_generation: u64::MAX,
            ..SessionLifecycle::default()
        };
        assert_eq!(session.start(), Err(LifecycleError::GenerationExhausted));
        assert_eq!(session.phase(), SessionPhase::Closed);
        assert!(serde_json::from_str::<SessionGeneration>("0").is_err());
    }

    #[test]
    fn transfer_counts_and_deserialization_are_validated() {
        assert!(TransferProgress::new(11, Some(10)).is_err());
        assert!(
            serde_json::from_str::<TransferProgress>(
                r#"{"transferred_bytes":11,"total_bytes":10}"#
            )
            .is_err()
        );
        assert_eq!(TransferProgress::new(0, Some(0)).unwrap().fraction(), None);
        assert_eq!(TransferProgress::new(12, None).unwrap().fraction(), None);
    }

    #[test]
    fn upload_completion_is_not_submission_or_printing() {
        let mut tracker = tracker();
        tracker
            .apply(event(JobObservation::TransferCompleted {
                transferred_bytes: 1024,
            }))
            .unwrap();
        let state = tracker.snapshot();
        assert!(state.transfer_completed);
        assert!(!state.locally_accepted);
        assert!(!state.remote_acknowledged);
        assert!(!state.admitted);
        assert_eq!(state.execution, ExecutionState::Unknown);
    }

    #[test]
    fn acknowledgements_and_admission_do_not_fabricate_execution() {
        let mut tracker = tracker();
        for observation in [
            JobObservation::LocallyAccepted,
            JobObservation::RemoteAcknowledged {
                remote_job_id: Some(JobId::new("remote-17").unwrap()),
            },
            JobObservation::JobAdmitted,
        ] {
            tracker.apply(event(observation)).unwrap();
        }
        assert_eq!(tracker.snapshot().execution, ExecutionState::Unknown);
        assert_eq!(tracker.snapshot().remote_outcome(), RemoteOutcome::Unknown);
    }

    #[test]
    fn late_acknowledgement_preserves_observed_execution() {
        let mut tracker = tracker();
        tracker
            .apply(event(JobObservation::ExecutionObserved(
                ExecutionState::Printing,
            )))
            .unwrap();
        tracker
            .apply(event(JobObservation::RemoteAcknowledged {
                remote_job_id: None,
            }))
            .unwrap();
        assert_eq!(tracker.snapshot().execution, ExecutionState::Printing);
        assert!(tracker.snapshot().remote_acknowledged);
        assert!(!tracker.snapshot().transfer_completed);
    }

    #[test]
    fn callbacks_require_both_session_and_job_correlation() {
        let mut tracker = tracker();
        let before = tracker.snapshot().clone();
        let mut stale = event(JobObservation::JobAdmitted);
        stale.generation = SessionGeneration::new(2).unwrap();
        assert_eq!(
            tracker.apply(stale).unwrap(),
            ApplyOutcome::IgnoredStaleSession
        );
        let mut other = event(JobObservation::JobAdmitted);
        other.job_id = JobId::new("other-job").unwrap();
        assert_eq!(tracker.apply(other).unwrap(), ApplyOutcome::IgnoredOtherJob);
        assert_eq!(tracker.snapshot(), &before);
    }

    #[test]
    fn local_stop_retains_unknown_remote_outcome_until_observed() {
        let mut tracker = tracker();
        tracker
            .apply(event(JobObservation::CancellationRequested))
            .unwrap();
        tracker
            .apply(event(JobObservation::LocalCancellationConfirmed))
            .unwrap();
        assert_eq!(
            tracker.snapshot().cancellation_outcome(),
            CancellationOutcome::LocalStoppedRemoteUnknown
        );
        tracker
            .apply(event(JobObservation::ExecutionObserved(
                ExecutionState::Completed,
            )))
            .unwrap();
        assert_eq!(
            tracker.snapshot().cancellation_outcome(),
            CancellationOutcome::RemoteCompleted
        );
    }

    #[test]
    fn remote_cancellation_requires_remote_evidence() {
        let mut tracker = tracker();
        tracker
            .apply(event(JobObservation::RemoteCancellationConfirmed))
            .unwrap();
        assert_eq!(tracker.snapshot().execution, ExecutionState::Cancelled);
        assert_eq!(
            tracker.snapshot().cancellation_outcome(),
            CancellationOutcome::RemoteCancelled
        );
    }

    #[test]
    fn transport_failure_does_not_claim_remote_job_failure() {
        let mut tracker = tracker();
        tracker
            .apply(event(JobObservation::TransportFailed {
                message: "connection lost after send".into(),
            }))
            .unwrap();
        assert!(tracker.snapshot().transport_failure.is_some());
        assert_eq!(tracker.snapshot().remote_outcome(), RemoteOutcome::Unknown);
    }

    #[test]
    fn terminal_execution_cannot_regress_or_silently_change_outcome() {
        let mut tracker = tracker();
        tracker
            .apply(event(JobObservation::ExecutionObserved(
                ExecutionState::Completed,
            )))
            .unwrap();
        let before = tracker.snapshot().clone();
        assert_eq!(
            tracker
                .apply(event(JobObservation::ExecutionObserved(
                    ExecutionState::Printing,
                )))
                .unwrap(),
            ApplyOutcome::IgnoredOutOfOrder
        );
        assert!(
            tracker
                .apply(event(JobObservation::RemoteCancellationConfirmed))
                .is_err()
        );
        assert_eq!(tracker.snapshot(), &before);
    }

    #[test]
    fn reordered_progress_cannot_erase_a_known_total_or_regress_bytes() {
        let mut tracker = tracker();
        tracker
            .apply(event(JobObservation::TransferProgress(
                TransferProgress::new(80, Some(100)).unwrap(),
            )))
            .unwrap();
        assert_eq!(
            tracker
                .apply(event(JobObservation::TransferProgress(
                    TransferProgress::new(50, Some(100)).unwrap(),
                )))
                .unwrap(),
            ApplyOutcome::IgnoredOutOfOrder
        );
        tracker
            .apply(event(JobObservation::TransferProgress(
                TransferProgress::new(90, None).unwrap(),
            )))
            .unwrap();
        assert_eq!(
            tracker.snapshot().transfer,
            Some(TransferProgress::new(90, Some(100)).unwrap())
        );
    }

    #[test]
    fn inconsistent_completion_is_transactional() {
        let mut tracker = tracker();
        tracker
            .apply(event(JobObservation::TransferProgress(
                TransferProgress::new(80, Some(100)).unwrap(),
            )))
            .unwrap();
        let before = tracker.snapshot().clone();
        assert!(
            tracker
                .apply(event(JobObservation::TransferCompleted {
                    transferred_bytes: 90,
                }))
                .is_err()
        );
        assert_eq!(tracker.snapshot(), &before);
    }

    #[test]
    fn remote_identifier_conflict_does_not_partially_mutate_state() {
        let mut tracker = tracker();
        tracker
            .apply(event(JobObservation::RemoteAcknowledged {
                remote_job_id: Some(JobId::new("remote-a").unwrap()),
            }))
            .unwrap();
        let before = tracker.snapshot().clone();
        assert_eq!(
            tracker.apply(event(JobObservation::RemoteAcknowledged {
                remote_job_id: Some(JobId::new("remote-b").unwrap()),
            })),
            Err(LifecycleError::RemoteJobIdChanged)
        );
        assert_eq!(tracker.snapshot(), &before);
    }
}
