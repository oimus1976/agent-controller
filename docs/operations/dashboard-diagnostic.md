# Dashboard publisher diagnostic · #359

This is a proposal for owner review. A passing test, digest or observation confers no live authority.
The existing private CI gate and its PowerShell attestations remain separate and unchanged.

## Trust boundary

Review the exact launcher, probe and private plan together. The trusted operator must independently
verify the launcher against the approved Git revision and the local plan fields against the registered
publisher task. The launcher is the trust root. It binds the exact probe bytes and private plan bytes
by SHA-256. There is no free-form operator command input or trust in a caller-provided digest.
The Python AST is compiled from the checked bytes. This is an exact artifact check, not a general
effect analyzer or a signed controller attestation. Do not use it for another script or for mutations.

## Offline acceptance

- The launcher requires isolated Windows Python with site loading and bytecode writes disabled,
  zero script arguments, and the private plan in a dedicated local working directory.
- An existing result blocks the attempt. Keep the result even on interruption. A new attempt needs
  fresh review and authorization. Never copy the private plan or raw logs into GitHub.
- Confirm the machine, medium integrity, local profile, interactive task principal, pending record,
  absent lock, dashboard revision, eight candidate files, config, public key and host pin.
- The only network actions are one strict SFTP listing and, after revision 1 and a second local
  preflight, one SSH hash query for nine fixed files. No fallback or automatic retry.
- A successful observation requires the expected previous index, previous JS and seven matching
  candidate assets. A pre-existing new index or any other drift requires investigation.
- The exclusive local result contains categories and counts. Verify its readback and exit status.
  No remote changes, scheduler changes, marker updates or deployment may follow automatically.

## Remaining decisions

Owner review of the exact PR and separate live authorization are required. The owner must confirm
the trusted runtime and account in the ordinary publisher environment. A restricted worker cannot
substitute for this context. Keep the frozen baseline in place until the independent trial releases it.
