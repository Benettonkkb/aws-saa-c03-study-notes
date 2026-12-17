# Failing-test demo

This demo shows that the pipeline blocks a broken change before anything is built or deployed.

## The story

The frontend reads `isCorrect` from the scoring API's response. A developer renames that field to `is_correct` to match Python style. The code still runs and the API still answers, so nothing looks broken until a student submits an answer and the quiz can't tell whether it was right.

The contract tests in `infrastructure/cloudformation/tests/test_contracts.py` call the real API code and check the response shape the frontend relies on. CodeBuild runs them in `pre_build`, before any image is built. A failed test stops the pipeline at **BuildAndTest**, so the approval step and the ECS deploy never start, and production keeps serving the last good version.

## Before you present

1. Confirm the pipeline is idle and the last run succeeded.
2. Open these tabs:
   - the CodePipeline execution history
   - the CodeBuild project
   - the quiz's CloudFront URL
3. Optional rehearsal, with no AWS calls. From `npower-capstone/`:
   ```bash
   pip install -r scoring-api/requirements.txt
   python infrastructure/cloudformation/tests/test_contracts.py
   ```
   It should end with `OK`.

## Live steps

1. **Break the contract.** In `scoring-api/app.py`, near the end of `score()`, change one word:
   ```diff
   -        isCorrect=set(selected) == set(question["correct"]),
   +        is_correct=set(selected) == set(question["correct"]),
   ```
2. **Show it failing locally** (optional, about 1 second):
   ```bash
   python infrastructure/cloudformation/tests/test_contracts.py
   ```
   Expect `KeyError: 'isCorrect'` and `FAILED (errors=1)`.
3. **Push it to the branch the pipeline watches.** This is `capstone/github-cicd` unless the deployment's `BRANCH` setting says otherwise.
   ```bash
   git commit -am "Rename isCorrect to is_correct"
   git push
   ```
4. **Show the pipeline.** A new execution starts within a minute.
   - **Source** succeeds.
   - **BuildAndTest** fails. Open the CodeBuild log and scroll to `KeyError: 'isCorrect'`.
   - **ApproveRelease** and **Deploy** never run. The pipeline view still shows their status from the *previous* release. Point at **Execution history**: the new execution is **Failed** and stopped at BuildAndTest.
5. **Show production is unaffected.** Reload the quiz and submit an answer. It still scores correctly.
6. **Revert.**
   ```bash
   git revert --no-edit HEAD
   git push
   ```
   The next execution passes BuildAndTest and waits at **ApproveRelease**. Reject the approval, or approve it if you want to show the normal release afterwards.

## Talking points

- **Fail fast, fail cheap.** The tests run before `docker build`, so a bad change costs about a minute of CodeBuild time, and no images reach ECR.
- **Defense in depth.** Even if a bad image got through, the manual approval and the ECS blue/green bake are later gates, and blue/green can roll back to the old task set.
- **Contract tests vs. unit tests.** These tests don't check every line. They protect the agreement between services: the fields one service sends and another reads. That matters most in a microservices app, where each service deploys on its own.

## If something goes wrong

| Symptom | Cause | Fix |
| --- | --- | --- |
| No new pipeline execution | Pushed to a different branch, or the CodeConnections link is broken | Check `git branch --show-current` against the deployment's `BRANCH` setting. In CodePipeline, choose **Release change** |
| BuildAndTest passes | The edit wasn't saved, or a different line was changed | Run the local test from step 2 before pushing |
| You forgot to revert and the next real change fails | The broken commit is still on the branch | Run step 6 |
