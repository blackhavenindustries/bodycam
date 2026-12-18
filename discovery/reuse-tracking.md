# Commercial-use correspondence tracking

Keep the tracker snapshot, mail events and proposed updates in the private local run folder. The reconciler reads files and creates a proposed tracker CSV and a JSON report. Review both before any separately authorized tracker update or follow-up.

1. Export the **Commercial Use** tab as CSV with the exact header below. Retain the untouched export. Before using an empty snapshot, verify that there are no existing rows to reconcile.
2. Use the authorized Gmail connector to retrieve the verified Sent message and current replies for each request. Save normalized events using the contract below. Check existing Sent IDs, request references and prior reply IDs before proposing any new row. Review reply authorship and the newly written text in each message. Exclude quoted history, signatures, boilerplate and permission claims from automatic acknowledgments when classifying the current reply.
3. Run the reconciler with the mailbox check date. Use distinct new output paths.
4. Resolve the holds and compare proposed rows to the source snapshot and Gmail evidence. Preserve verified restrictions and conditional terms in the tracker. Read back approved changes by Case ID and Sent ID. A due flag identifies a correspondence follow-up for review.

```csv
Case ID,Agency,Reference,Destination,Sent date,Sent ID,Thread ID,Status,Last checked,Reply ID,Agency response or next action,Follow-up date,Follow-up,Source
```

```powershell
python discovery/reuse_tracking.py --tracker private/snapshot.csv --events private/events.json --as-of 2026-12-17 --output private/proposal.csv --report private/report.json
```

Use UTF-8 inputs and dates in `YYYY-MM-DD` format. The JSON root is an object with an `events` array. Include the Gmail message ID, Gmail thread ID, message date and a private evidence locator. Use a verified outbound message from Sent to add a new request. The Case ID must come from the verified tracker or request record. The reference may be empty. Set `source` to the verified Sent evidence locator. The new row starts at **Awaiting response**. Further mail checks can carry only replies, with the previously recorded reply included when needed to establish order.

```json
{
  "events": [
    {
      "kind": "sent",
      "id": "sent-message-id",
      "thread_id": "thread-id",
      "date": "2026-12-10",
      "case_id": "CASE-ID",
      "agency": "Example Police Department",
      "reference": "PRR-123",
      "destination": "records@example.org",
      "source": "gmail:sent-message-id"
    },
    {
      "kind": "reply",
      "id": "reply-message-id",
      "thread_id": "thread-id",
      "date": "2026-12-14",
      "status": "Automatic reply",
      "source": "gmail:reply-message-id",
      "evidence": {
        "reviewed": true,
        "current_message": true,
        "automatic": true,
        "excerpt": "Your message has been received.",
        "summary": "Automatic acknowledgment. Await an agency response."
      }
    }
  ]
}
```

Assign reply statuses from reviewed evidence. **Automatic reply** covers automatic acknowledgment. **Delivery failed** covers a verified failure notice. The remaining statuses require confirmed agency authorship and an explicit human-response finding.

| Status | Evidence |
| --- | --- |
| No agency restrictions | The agency expressly answers that it imposes no applicable use restrictions. Record the scope of its answer. |
| Conditional use | The agency specifies applicable conditions. Preserve their substance. |
| Restricted | The agency explicitly identifies a prohibition or restriction. Record its scope. |
| Unclear | The agency responds, but its current answer leaves the relevant terms unresolved. Document what is missing. |

Every reply needs `reviewed: true`, `current_message: true`, a supporting `excerpt` from the current message and a `summary` suitable for the tracker. The four agency-response statuses also require `agency_verified: true` and `automatic: false`. For a reply outside the original Gmail thread, include `agency`, `reference` and `match_verified: true` after verifying both against the current correspondence and the request. The agency and reference must identify exactly one row. Exact thread matches also hold when a supplied agency or reference conflicts with the row. If the request match or the evidence is uncertain, record a hold and keep the supporting details local.

The proposed `Last checked` date is the supplied check date for the rows checked in this mailbox pass. Supply a snapshot covering the requests actually checked. The report contains `holds` keyed by message ID and `follow_up_due` entries keyed by Case ID and Sent ID. Awaiting and automatic-reply rows become due seven calendar days after the Sent date. An automatic reply cannot replace recorded agency terms. When two findings conflict, check their current text and timing before changing tracker terms. An agency's answer describes that agency's stated terms. Record any other unresolved rights and retain the established human and release review steps.

Run the local tests with `python -m unittest discover -s discovery -p test_reuse_tracking.py`.
For a verified portal submission without a Gmail thread, use a unique agency-qualified receipt ID, the actual reference and receipt source, and set `portal_verified` to true. For a verified replacement use `replaces_sent_id` pointing to the failed send. Keep the failure row and evidence. Review shared threads manually. Hold changed restrictions even when the status label stays the same.
