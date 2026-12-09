//! Runtime-independent publication contracts and deterministic batch dispatch.
//!
//! Hosts supply the actual network implementation. Dispatch is synchronous and
//! belongs on a host worker. There are no implicit retries: an uncertain outcome
//! must not cause a print command to be submitted twice.

use std::sync::{
    Arc,
    atomic::{AtomicBool, Ordering},
};

use thiserror::Error;

/// A cancellation request shared with a host transport. Cancellation is irreversible.
#[derive(Clone, Debug, Default)]
pub struct CancellationToken(Arc<AtomicBool>);

impl CancellationToken {
    pub fn new() -> Self {
        Self::default()
    }

    /// Requests cancellation. This does not establish a remote outcome.
    pub fn cancel(&self) {
        self.0.store(true, Ordering::Release);
    }

    pub fn is_cancelled(&self) -> bool {
        self.0.load(Ordering::Acquire)
    }
}

/// An MQTT publication topic, not a subscription filter.
#[derive(Clone, Debug, PartialEq, Eq, Hash)]
pub struct Topic(String);

#[derive(Clone, Debug, Error, PartialEq, Eq)]
pub enum TopicError {
    #[error("a publication topic must not be empty")]
    Empty,
    #[error("a publication topic exceeds the MQTT UTF-8 byte limit")]
    TooLong,
    #[error("a publication topic cannot contain NUL or subscription wildcards")]
    InvalidCharacter,
}

impl Topic {
    pub fn new(value: impl Into<String>) -> Result<Self, TopicError> {
        let value = value.into();
        if value.is_empty() {
            return Err(TopicError::Empty);
        }
        if value.len() > u16::MAX as usize {
            return Err(TopicError::TooLong);
        }
        if value.contains(['\0', '+', '#']) {
            return Err(TopicError::InvalidCharacter);
        }
        Ok(Self(value))
    }

    pub fn as_str(&self) -> &str {
        &self.0
    }
}

/// The supported pairing is one payload to many topics, or one payload per topic.
/// Topic positions are zero-based and remain stable in the resulting report.
#[derive(Clone, Debug)]
pub struct BatchPlan {
    payloads: Vec<Vec<u8>>,
    topics: Vec<Topic>,
}

#[derive(Clone, Debug, Error, PartialEq, Eq)]
pub enum BatchError {
    #[error("a batch requires at least one payload and one topic")]
    Empty,
    #[error("unsupported batch shape: {payloads} payloads and {topics} topics")]
    UnsupportedShape { payloads: usize, topics: usize },
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct PlannedPublication<'a> {
    pub topic_index: usize,
    pub payload_index: usize,
    pub topic: &'a Topic,
    pub payload: &'a [u8],
}

impl BatchPlan {
    pub fn new(payloads: Vec<Vec<u8>>, topics: Vec<Topic>) -> Result<Self, BatchError> {
        if payloads.is_empty() || topics.is_empty() {
            return Err(BatchError::Empty);
        }
        if payloads.len() != 1 && payloads.len() != topics.len() {
            return Err(BatchError::UnsupportedShape {
                payloads: payloads.len(),
                topics: topics.len(),
            });
        }
        Ok(Self { payloads, topics })
    }

    pub fn len(&self) -> usize {
        self.topics.len()
    }

    /// An accepted plan is never empty.
    pub fn is_empty(&self) -> bool {
        self.topics.is_empty()
    }

    pub fn publications(&self) -> impl ExactSizeIterator<Item = PlannedPublication<'_>> + '_ {
        self.topics.iter().enumerate().map(|(topic_index, topic)| {
            let payload_index = if self.payloads.len() == 1 {
                0
            } else {
                topic_index
            };
            PlannedPublication {
                topic_index,
                payload_index,
                topic,
                payload: &self.payloads[payload_index],
            }
        })
    }
}

/// Acceptance by the local transport. This is not a server or printer receipt.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct LocalReceipt {
    pub local_message_id: Option<String>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TransportErrorKind {
    Cancelled,
    Timeout,
    Unavailable,
    Rejected,
    InvalidResponse,
    Other,
}

/// What the transport can establish about delivery when an operation fails.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum DeliveryCertainty {
    /// The transport has evidence that this request was not sent.
    NotSent,
    /// Sending may have occurred; retries require reconciliation by the host.
    Unknown,
}

#[derive(Clone, Debug, Error, PartialEq, Eq)]
#[error("{kind:?}: {message}")]
pub struct TransportError {
    pub kind: TransportErrorKind,
    pub delivery: DeliveryCertainty,
    /// A host-provided diagnostic. Do not put credentials or payloads in it.
    pub message: String,
}

impl TransportError {
    /// Conservatively assumes delivery is unknown until a transport proves otherwise.
    pub fn new(kind: TransportErrorKind, message: impl Into<String>) -> Self {
        Self {
            kind,
            delivery: DeliveryCertainty::Unknown,
            message: message.into(),
        }
    }

    pub fn not_sent(kind: TransportErrorKind, message: impl Into<String>) -> Self {
        Self {
            kind,
            delivery: DeliveryCertainty::NotSent,
            message: message.into(),
        }
    }
}

/// Adapter implemented by a host's MQTT/network client.
///
/// Implementations must use bounded waits, observe cancellation during blocking
/// work, and return an honest delivery certainty on failure. The dispatcher can
/// check cancellation between calls; it cannot interrupt an uncooperative client.
pub trait PublishTransport {
    fn publish(
        &mut self,
        topic: &Topic,
        payload: &[u8],
        cancellation: &CancellationToken,
    ) -> Result<LocalReceipt, TransportError>;
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum BatchFailurePolicy {
    /// Stop after the first failure. Later topics are explicitly unattempted.
    #[default]
    Stop,
    /// Attempt other topics after non-cancellation errors. Never retry a topic.
    Continue,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum NotAttemptedReason {
    Cancelled,
    StoppedAfterFailure,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum PublicationOutcome {
    AcceptedLocally(LocalReceipt),
    Failed(TransportError),
    NotAttempted(NotAttemptedReason),
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct TopicPublication {
    pub topic_index: usize,
    pub payload_index: usize,
    pub topic: Topic,
    pub outcome: PublicationOutcome,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct BatchReport {
    publications: Vec<TopicPublication>,
}

impl BatchReport {
    pub fn publications(&self) -> &[TopicPublication] {
        &self.publications
    }

    pub fn all_locally_accepted(&self) -> bool {
        !self.publications.is_empty()
            && self
                .publications
                .iter()
                .all(|p| matches!(p.outcome, PublicationOutcome::AcceptedLocally(_)))
    }

    pub fn failed_positions(&self) -> impl Iterator<Item = usize> + '_ {
        self.publications.iter().filter_map(|p| {
            matches!(p.outcome, PublicationOutcome::Failed(_)).then_some(p.topic_index)
        })
    }

    pub fn unattempted_positions(&self) -> impl Iterator<Item = usize> + '_ {
        self.publications.iter().filter_map(|p| {
            matches!(p.outcome, PublicationOutcome::NotAttempted(_)).then_some(p.topic_index)
        })
    }
}

/// Dispatches each planned topic at most once and retains all result positions.
///
/// A successful receipt observed concurrently with cancellation is retained as
/// local acceptance. It cannot truthfully be changed into "not sent".
pub fn dispatch_batch(
    transport: &mut impl PublishTransport,
    plan: &BatchPlan,
    cancellation: &CancellationToken,
    policy: BatchFailurePolicy,
) -> BatchReport {
    let mut stop_reason = None;
    let publications = plan
        .publications()
        .map(|p| {
            if stop_reason.is_none() && cancellation.is_cancelled() {
                stop_reason = Some(NotAttemptedReason::Cancelled);
            }
            let outcome = if let Some(reason) = stop_reason {
                PublicationOutcome::NotAttempted(reason)
            } else {
                match transport.publish(p.topic, p.payload, cancellation) {
                    Ok(receipt) => PublicationOutcome::AcceptedLocally(receipt),
                    Err(error) => {
                        if error.kind == TransportErrorKind::Cancelled {
                            stop_reason = Some(NotAttemptedReason::Cancelled);
                        } else if policy == BatchFailurePolicy::Stop {
                            stop_reason = Some(NotAttemptedReason::StoppedAfterFailure);
                        }
                        PublicationOutcome::Failed(error)
                    }
                }
            };
            TopicPublication {
                topic_index: p.topic_index,
                payload_index: p.payload_index,
                topic: p.topic.clone(),
                outcome,
            }
        })
        .collect();
    BatchReport { publications }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn topics(n: usize) -> Vec<Topic> {
        (0..n)
            .map(|n| Topic::new(format!("fixture/device/{n}")).unwrap())
            .collect()
    }

    #[derive(Default)]
    struct FixtureTransport {
        calls: Vec<(String, Vec<u8>)>,
        fail_at: Option<usize>,
        cancel_after_first: bool,
        cancelled_error: bool,
    }

    impl PublishTransport for FixtureTransport {
        fn publish(
            &mut self,
            topic: &Topic,
            payload: &[u8],
            cancellation: &CancellationToken,
        ) -> Result<LocalReceipt, TransportError> {
            let index = self.calls.len();
            self.calls.push((topic.as_str().into(), payload.into()));
            if self.cancel_after_first && index == 0 {
                cancellation.cancel();
            }
            if self.fail_at == Some(index) {
                let kind = if self.cancelled_error {
                    TransportErrorKind::Cancelled
                } else {
                    TransportErrorKind::Timeout
                };
                return Err(TransportError::new(kind, "synthetic transport failure"));
            }
            Ok(LocalReceipt {
                local_message_id: Some(index.to_string()),
            })
        }
    }

    #[test]
    fn broadcast_reuses_payload_and_preserves_topic_positions() {
        let plan = BatchPlan::new(vec![b"one".to_vec()], topics(3)).unwrap();
        let actual: Vec<_> = plan
            .publications()
            .map(|p| (p.topic_index, p.payload_index, p.payload))
            .collect();
        assert_eq!(
            actual,
            vec![
                (0, 0, &b"one"[..]),
                (1, 0, &b"one"[..]),
                (2, 0, &b"one"[..])
            ]
        );
    }

    #[test]
    fn equal_counts_pair_by_position() {
        let plan = BatchPlan::new(vec![b"a".to_vec(), b"b".to_vec()], topics(2)).unwrap();
        let mut transport = FixtureTransport::default();
        let report = dispatch_batch(
            &mut transport,
            &plan,
            &CancellationToken::new(),
            BatchFailurePolicy::Stop,
        );
        assert_eq!(
            transport.calls,
            vec![
                ("fixture/device/0".into(), b"a".to_vec()),
                ("fixture/device/1".into(), b"b".to_vec())
            ]
        );
        assert!(report.all_locally_accepted());
    }

    #[test]
    fn many_payloads_to_one_topic_is_not_supported() {
        assert!(matches!(
            BatchPlan::new(vec![vec![], vec![]], topics(1)),
            Err(BatchError::UnsupportedShape {
                payloads: 2,
                topics: 1
            })
        ));
        assert!(matches!(
            BatchPlan::new(vec![], topics(1)),
            Err(BatchError::Empty)
        ));
        assert!(matches!(
            BatchPlan::new(vec![vec![]], topics(0)),
            Err(BatchError::Empty)
        ));
    }

    #[test]
    fn partial_failure_does_not_masquerade_as_success() {
        let plan = BatchPlan::new(vec![vec![]], topics(3)).unwrap();
        let mut transport = FixtureTransport {
            fail_at: Some(1),
            ..Default::default()
        };
        let report = dispatch_batch(
            &mut transport,
            &plan,
            &CancellationToken::new(),
            BatchFailurePolicy::Continue,
        );
        assert!(!report.all_locally_accepted());
        assert_eq!(report.failed_positions().collect::<Vec<_>>(), vec![1]);
        assert_eq!(transport.calls.len(), 3);
        assert_eq!(report.unattempted_positions().count(), 0);
    }

    #[test]
    fn stop_policy_preserves_unattempted_suffix_and_does_not_retry() {
        let plan = BatchPlan::new(vec![vec![]], topics(3)).unwrap();
        let mut transport = FixtureTransport {
            fail_at: Some(0),
            ..Default::default()
        };
        let report = dispatch_batch(
            &mut transport,
            &plan,
            &CancellationToken::new(),
            BatchFailurePolicy::Stop,
        );
        assert_eq!(transport.calls.len(), 1);
        assert_eq!(report.failed_positions().collect::<Vec<_>>(), vec![0]);
        assert_eq!(
            report.unattempted_positions().collect::<Vec<_>>(),
            vec![1, 2]
        );
        assert!(
            matches!(&report.publications()[0].outcome, PublicationOutcome::Failed(e) if e.delivery == DeliveryCertainty::Unknown)
        );
    }

    #[test]
    fn cancellation_before_dispatch_sends_nothing() {
        let plan = BatchPlan::new(vec![vec![]], topics(2)).unwrap();
        let token = CancellationToken::new();
        token.cancel();
        let mut transport = FixtureTransport::default();
        let report = dispatch_batch(&mut transport, &plan, &token, BatchFailurePolicy::Continue);
        assert!(transport.calls.is_empty());
        assert_eq!(
            report.unattempted_positions().collect::<Vec<_>>(),
            vec![0, 1]
        );
        assert!(!report.all_locally_accepted());
    }

    #[test]
    fn cancellation_during_acceptance_retains_the_accepted_receipt() {
        let plan = BatchPlan::new(vec![vec![]], topics(2)).unwrap();
        let mut transport = FixtureTransport {
            cancel_after_first: true,
            ..Default::default()
        };
        let report = dispatch_batch(
            &mut transport,
            &plan,
            &CancellationToken::new(),
            BatchFailurePolicy::Continue,
        );
        assert_eq!(transport.calls.len(), 1);
        assert!(matches!(
            report.publications()[0].outcome,
            PublicationOutcome::AcceptedLocally(_)
        ));
        assert_eq!(
            report.publications()[1].outcome,
            PublicationOutcome::NotAttempted(NotAttemptedReason::Cancelled)
        );
    }

    #[test]
    fn cancellation_error_stops_even_under_continue_policy() {
        let plan = BatchPlan::new(vec![vec![]], topics(3)).unwrap();
        let mut transport = FixtureTransport {
            fail_at: Some(0),
            cancelled_error: true,
            ..Default::default()
        };
        let report = dispatch_batch(
            &mut transport,
            &plan,
            &CancellationToken::new(),
            BatchFailurePolicy::Continue,
        );
        assert_eq!(transport.calls.len(), 1);
        assert_eq!(
            report.unattempted_positions().collect::<Vec<_>>(),
            vec![1, 2]
        );
    }

    #[test]
    fn publication_topics_reject_filters_and_validate_byte_length() {
        for value in ["", "device/#", "device/+", "device\0status"] {
            assert!(Topic::new(value).is_err());
        }
        assert!(Topic::new("a".repeat(65535)).is_ok());
        assert!(matches!(
            Topic::new("é".repeat(32768)),
            Err(TopicError::TooLong)
        ));
        assert!(Topic::new("device/é/status").is_ok());
    }
}
