# Shared infrastructure maintenance (2027-01-02)

This change hardens the existing application, not a new product or data model.

- Preserve the shared audio/recording controls (#824, #801), the shared viewport/dialog conventions (#825), learning actions (#823), and earlier traffic and derivative-cache work (#783, #793). Do not duplicate the open backup (#830), Toofish PDF (#829), or Treedays (#831, #828) work.
- Common request quotas retain the five-minute sliding window and existing route limits. Expired buckets are reclaimed even when the original clients never return. The bounded process-local quota table does not evict active buckets or trust extra forwarded headers. At its ceiling new keys are temporarily throttled. It is not a distributed rate limiter.
- Common JSON transport only coalesces equivalent unscoped in-flight reads, including request projection and member/teacher identity. Writes invalidate the map; responses are isolated copies. Nothing is persisted in a browser cache by this change.
- Public thumbnails retain private conditional caching and the existing derived-image cache. A new request checks publication before returning a 304; an unpublished post remains 404/no-store. A browser must revalidate before reusing a cached thumbnail (a previously delivered copy cannot be recalled).
- No database schema change, payments, account lockout, new storage service, or production data migration. CI must pass on the integrated revision before merge; verify the deployed revision and health afterwards.

Operational follow-ups remain separate: verify recoverable external backups and Render disk capacity before any migration, obtain approved external-object-storage credentials and cost estimates, and enroll administrator MFA before enforcing it. Use actual production metrics rather than assumed bandwidth or memory savings.
