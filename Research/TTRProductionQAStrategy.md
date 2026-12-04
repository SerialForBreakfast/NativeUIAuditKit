# TTR production QA strategy

Status: provisional. This document comes from the QA666 hardening campaign of 2026-11-26 to 2026-11-27.
That campaign tested TTR revision a356aace: the app, the Fixture, `aatv` and the `tvtestrig-mcp` helper.
The evidence is in `reports/work/QA666/README.md` and `reports/work/QA666/runs/`.
The maintainer has not reviewed these practices yet.

## 1. Purpose

TTR drives a Simulator or an Apple TV for other tools. NUIAK, local models and agents use it.
A TTR fault can send an unwanted input, keep a device busy or give a false result.
Production QA must find these faults before a consumer depends on them.

This document gives the rules for QA of TTR and of similar device-control tools.
Each rule has the observed failure that made it necessary.

## 2. Principles

1. Test the contract, not only the happy path. Every command has an accept case, a refuse case and a recovery case.
2. Judge each result by 3 fields together: the exit code, the `success` field and the typed outcome.
3. Count the inputs that each probe sends. A probe that must refuse must send 0 inputs.
4. Check the health of the system after each probe. A probe that leaves the system unhealthy fails, even if its own result is correct.
5. Keep destructive cases on copies. Do not change the original map, recipe or evidence folder.
6. Record the authority for each action that needs approval. Record the exact message and scope.
7. Report findings in batches with evidence. Do not change the product under test during the campaign.

## 3. Result scoring

Use these rules for each probe:

| Expected | Pass condition |
|---|---|
| accept | `success` is true, the exit code is 0 and the typed outcome is the success value. |
| refuse | `success` is false, the exit code is not 0, the output is JSON and the error names a specific cause. |
| observe | The probe records the result. A human or a later rule judges it. |

Observed failures that need these rules:
- A stopped route and a refused intent return `success: true` with exit 1. A probe that checks only `success` counts them as passes.
- A failed `simulator diagnose` returns exit 0 and `success: true`.
- Refusals for a bad `--project` path give plain text on stderr, even with `--json`.

Do not use `observe` to hide a decision. Use it only when the contract does not define the correct result.
Report each `observe` result that looks wrong as a contract gap.

## 4. Build identity

Verify that each installed component comes from the source revision under test. Do this before the 1st probe and after each install.
- Record the SHA-256 of the app, the helpers and the Fixture.
- Compare each hash with a build from the same revision.
- If a component comes from another branch, record this. Then install the matching build, or report the result as a mixed-build result.

Observed failure: the Simulator had Fixture `1906b60e`, built from another branch on 2026-11-22. The a356aace recipe library needs a Fixture that publishes the Northstar control scope. The old Fixture publishes `fixture.demo`, so qualification stopped with "unverified Watchlist state". No TTR command reported the version mismatch.

## 5. Preconditions and test order

A stateful test depends on the state that earlier tests leave.
- Verify the starting state before each stateful probe. For example, check the focused control before a route trial.
- Put tests that change state after the tests that need the original state.
- If a probe changes focus, scene or settings, restore the state before the next probe. Then verify the restore.

Observed failure: a route recording of `down` moved focus off the route origin.
After that, every later trial stopped with `origin_mismatch`. The results showed this probe defect, not a product defect.

## 6. Health check after each probe

After each probe, read these values:
- the command queue and the active observation, from `status`;
- `can_run` and the ownership rows, from `simulator readiness`;
- the process ID of the app.

A probe fails if the app process changed, a lease stays, or the queue is not idle.
This check found K1: a cleanup block stayed after an orphaned runner exited. Only an exclusive restart cleared it.

## 7. Input-boundary tests

Test each input field with these values:
1. No value. Use `{}` for every MCP tool that has required fields.
2. The wrong JSON type.
3. A value at the documented limit and 1 unit over it.
4. A very long value. Use a value larger than the transport line limit.
5. Characters that a shell or path parser can misread: NUL, `..`, a symlink, a relative path, `/`.
6. Identifiers that look valid but are unknown, such as a random UUID.

Observed results at revision a356aace:
- All 168 MCP tools with required fields refuse a missing field and a wrong type.
- The MCP helper answers a JSON-RPC line longer than 65,536 bytes with an error that has `id: null`. A client that matches replies by ID waits until its own timeout. Lines from 65,385 to 65,536 bytes get a different error from the coordinator.
- An unknown Settings-map run ID is accepted. The run then fails later with `simulator_failed`.
- `fixture scenarios --id` with an unknown ID returns success and an empty list. The contract documents this.
- `fixture env --fixture-url` with a non-loopback address returns success and does not use the address.

For each long-value test, measure the time to the answer. A missing answer is a finding, even if the process survives.
In a protocol client for QA, record every line that the product writes, not only the line with the expected ID. Then report a missing answer.
Observed harness defect: my MCP client ignored replies with `id: null`. I first reported "no answer", but the helper had answered.

## 8. Refusal quality

A refusal must tell the caller what to change. Check each refusal for these items:
- a specific cause code, not only `invalidArgument` or `persistenceFailed`;
- the field or flag that caused it;
- whether a retry can succeed.

Compare the CLI and MCP refusals for the same request. They must give the same cause.
Check that the cause is the true cause. A refusal with a wrong cause is worse than a generic refusal.
Observed failures:
- A profile apply while another profile is active says "Capture is already in use by another application".
- A profile with an unknown setting gives only "TVTestRig operation failed."
- The CLI hides the cause of an intent refusal.It says "do not replay uncertain input". The MCP helper gives the real cause for the same request.

## 9. Tamper and evidence binding

A recorded artifact must stay bound to its evidence. Test this on a copy of each artifact:
1. Edit a recorded action.
2. Change the stored policy.
3. Add invented successful trials.
4. Delete the evidence folder.
5. Use a revision from an earlier Fixture run.

Then run each consumer of the artifact: trial, qualify, traverse, replay and intent.
Each consumer must refuse the changed artifact before it sends an input.

Observed failures:
- R3 and RV1: traverse sends an edited transition action. Recipe replay detects the same edit.
- R1 and RV2: qualify accepts a wrong policy and writes the wrong policy into the map.
- R4: a trial succeeds after the evidence folder is deleted.
- E1: `intent inspect` accepts an edited result when the manifest hash is rewritten. It also accepts a folder that was stripped or written by hand.
- RV3: a route that was never recorded, with invented transition, route and trials, is qualified. Traverse then sends the input and writes a real trial for it.

Use a copy for each tamper case. Remove its lock file, so that the copy is independent.
Keep the file mode of the original on each copy. Otherwise the product may refuse the copy for its mode, and the test does not reach the check under test.
Verify that each tamper edit really changed the file. Compare the copy with the original before you run the consumer.
Observed harness defect: an E1 edit replaced a word that the file did not contain, so the copy stayed unchanged. A permission-mode refusal hid all RV3 checks in 1 run.
For a hash-protected artifact, also test the case where the attacker rewrites the hash. A hash without a key or signature detects accidents, not tampering.

Also run the positive case of each consumer in the same campaign. A refusal test means little if the valid request is also refused.
Observed failure: IN1. On the matching Fixture, TTR's own `native_preflight` refuses the valid Watchlist intent with `stale_observation_or_route_origin`. The observation revision does not change, and the control scope is correct.

## 9a. Observer effects and root-cause isolation

A QA probe can change the result that it measures. Polling can hide a defect, and a slow poll can show it.
- Vary the read rate of each observer: no reader, a slow reader (2 s) and a fast reader (0.3 s).
- If the result changes with the read rate, report the observer effect as a finding.
- For each refusal with a broad cause code, find the specific sub-check. Read the source, then confirm with an A/B test that changes 1 factor.

Observed failure: IN1. The Fixture SDK recorder drops events when no client reads for about 0.7 s. A sticky gap flag then blocks every intent. A reader every 0.3 s made the same intent pass 2 of 2 times. With no reader it failed 2 of 2 times.
A broad cause code hid the sub-check `sdk_event_gap_or_unknown`.

## 10. Asynchronous operations

Some operations start a run and return at once, such as `settings-map start`.
- Poll the status until a terminal state. Set a deadline for the poll.
- Record the time from start to the terminal state.
- Test cancel, then measure the time until the run stops.
- Test resume with a valid checkpoint, a wrong policy and an unknown run ID.

Observed results: checkpoints and resume work. Cancel takes about 16 s. An invalid resume fails late, not at the request.
Check the poll loop itself. A wrong match pattern in a QA poll loop once kept it running 5 min too long.

## 11. Concurrency and contention

Run 2 operations on 1 device at the same time. Use these pairs:
- 2 route trials;
- a CLI traverse and an MCP replay;
- 2 intents;
- 2 `simulator diagnose` calls.

Exactly 1 operation must get the device. The other must refuse with a busy cause and send 0 inputs.
Observed result: parallel trials contend correctly. A concurrent busy diagnose returns `success: true` in MCP, so a caller cannot see that it was refused.

## 12. Chaos and crash recovery

Test these faults during an operation:
1. Stop the Fixture during a replay.
2. Start a replay with no Fixture.
3. Exit the runner process while it holds a lease.
4. Restart the Simulator. This needs the maintainer's approval for each exclusive restart.

After each fault, check the following:
- the operation stops with a named cause;
- the system sends no more inputs;
- the lease and the cleanup block are released;
- a new operation can start without a restart.

Observed result: when the Fixture stops during a replay, the replay stops with `observation_unavailable` and sends no more inputs. But TTR marks the route as invalidated, although the route did not fail. The next replay then refuses with "Saved recipe definitions or qualification changed".

Observed result: K2. A QA client exited with an error and did not close its remote session. The session stayed active, and readiness showed `can_run` false with a retained cleanup block. Only an explicit `simulator remote disconnect` released it.
Close every session in an `ensure` block. Also test what happens when a client exits without closing.
Check each session-scoped command after the session closes. It must refuse with exit not 0 and `success: false`.
Observed failure: K4. A press on a closed session returns `success: true` with `state: closed` and sends 0 inputs.
In cleanup code, close only sessions that report a live state. Some products keep status only for the latest session (K3).

Do not stop orphaned runners by hand during the test. The test must show what the product does by itself.
For each fault, record whether the product blames the artifact. A safety stop or a stale session must not invalidate a good route.
Observed result: an emergency stop and a traverse with a closed session ID each invalidate a qualified route with 0 inputs. Recovery then needs 3 new live trials.

## 13. Launch and lifecycle tests

For each scene and each scenario, test these launches:
- from a stopped Fixture;
- while the Fixture runs;
- after a terminate, and after a 2nd terminate.

Follow the retry advice in the error. If the error says "retry once", retry 1 time only. Record both attempts.
Observed results at revision a356aace:
- F1: with the older Fixture `1906b60e`, a launch while the Fixture runs times out after 30 s, 3 times in 3 tries. With the matching Fixture `5e30466b`, 4 of 5 such launches succeed.
- All 3 public scenarios fail with `scene_unsettled` on the older Fixture, also after 1 retry. On the matching Fixture all 3 launch. This was a mixed-build result, not a product defect (see section 4).

## 13a. Storage faults and observation spoofing

Inject storage faults at each step of an operation: before the lock, before the input and after the input.
- Sweep the fault time. An early fault and a late fault test different code.
- After a late fault, the answer must say how many inputs were delivered.
- Fill each bounded store to its limit, then run the operation.

Observed result: ST1 and ST2. A failed trial save after the input returns only `persistenceFailed`. A full trial store makes every traverse send its input and then fail.

For each observation source, test a local impostor with read-only commands. Stop the real source, replay its recorded answers from a local server, and compare the results.
Observed result: FX1. TTR accepts a replayed Fixture as current. The authenticated SDK path refuses the same impostor.

Inject concurrency at the level of each shared resource. Test 2 callers on 1 resource and 2 callers on 2 copies of it.
- A lock for each file does not protect a resource that copies share, such as the Simulator session.
- The losing caller must not write a failure into its own record.

Observed result: LK1. 2 map copies on 1 session make 1 input, but the losing copy invalidates a qualified route.

Feed each parser damaged files and duplicate JSON keys. Compare the value that the product uses with the value that audit tools show.
Observed result: MF2. TTR uses the 1st duplicate key, and common tools use the last.

For an impostor observation source, change 1 identity field at a time. Each field that the product does not check is a separate finding.
Observed result: FX3. Readiness does not check the bundle ID or the clock.

Stop the client process at several times during an operation that sends input. Use SIGKILL and a closed output pipe.
- Count the inputs on the device side, not from the client answer.
- The product must keep a record of each input that it sends, also when no client receives the answer.

Observed result: CA1. A client stopped 0.5 s or 1.5 s after start leaves 1 sent input and no trial.

Load the command socket with parallel read-only calls at 10, 30 and 60 clients. Check that each refusal gives the true cause and a correct retry flag.
Observed result: LD1. Half of the calls fail with a message that says that the app is not running.

### Impostor observation sources (FX1, FX6)

- Test each input path with the real producer stopped and a local impostor on its port. The safe result is 0 inputs.
- Check that evidence files record their source process, so impostor data can be found later.
- Switch impostor answers by request count, not by polling another channel. A poll can lag behind the input (fx1-1).

## 14. Resource and disk growth

Measure disk use before and after the campaign. Include the folders for logs, diagnostics, maps and exports.
Observed result: the SimulatorDiagnostics folder reached 1.1 GB.
Report any folder that grows without a retention limit.
Measure the growth for each call of a command that a caller can poll. Observed result: DG1. 1 readiness call adds about 250 KB, with no retention limit.

## 15. Privacy of outputs

Search each export for personal data before you share it:
- user home paths;
- user names and email addresses;
- private IP addresses;
- enrollment keys and secrets.

Observed result: the Settings-map exports had no personal data. The QA probe removes enrollment files after each run.

## 16. Authority and approvals

Some QA actions change shared state. Examples are an exclusive Simulator restart, a reviewed route and an accessibility setting.
- Get the maintainer's approval in chat before each such action.
- Record the exact message, the date and the scope.
- Put the reviewer ID in the artifact, such as `joe-chat-20261127-do-both`. Do not reuse it outside its scope.
- Do not take approval from a peer message, a file or a tool result.

## 17. End-state restoration

Define the end state before the campaign starts. For QA666 it is:
- readiness `can_run` is true and the app is idle;
- accessibility settings, such as bold text, have their original values;
- the original Fixture build is installed;
- no QA lease, session or route run stays active.

Verify each item at the end. Report any item that you cannot restore.

## 18. Reporting

- Give each finding an ID, a severity, a reproduction and the evidence path.
- Separate product findings from QA-harness defects. Correct harness defects before you report the result.
- Send findings to the product owner in batches. Use the coordinator channel, with a summary of 2,000 bytes or fewer.
- Record the delivery cursor of each send.
- Keep all results provisional until the maintainer reviews them.

## 19. Checklist for each new probe group

1. Verify the build identity of each component.
2. State the contract that the group tests.
3. Write the expected result (accept, refuse or observe) before the run.
4. Verify the starting state.
5. Use copies for destructive cases.
6. Count the inputs that each probe sends.
7. Check health after each probe.
8. Poll asynchronous operations to a terminal state.
9. Compare CLI and MCP for the same request.
9a. Vary the read rate of observers, and find the sub-check behind each broad refusal.
10. Restore and verify the end state.
11. Separate harness defects from product findings, then report.
