# Sprint 3 review (SW-043)

Sprint 3 ran 9–22 November 2026. This note was written on 1 December, after that window. It records what is on `main` and what is still an open pull request. Approval does not merge a pull request.

## Goal

The training sittings are on disk, the first posture and distance comparison is logged, the UTA videos become minute rows, and the midterm presentation is given.

## Task status

| ID | Task | Owner | Status on 1 Dec |
| --- | --- | --- | --- |
| SW-075 | SitWise-Desk training set, at least 8 people besides the team | Ece + Buse | Eight outsider CSVs checked on disk. Not in the repository |
| SW-076 | Posture and distance models v1, compared with the rule | Ece | Open PR #39. Review still required |
| SW-080 | UTA-RLDD minute features, video not kept | Ece | Open PR #40. Review still required |
| SW-037 | `/alerts` and `/feedback` | Buse | Routes exist and return 501. Not implemented |
| SW-077 | Midterm form | Ece + Buse | The midterm presentation was given |
| SW-041 | Milestone M2, midterm delivery | Ece + Buse | Closed by the same presentation |
| SW-043 | This review | Ece + Buse | This file |

Two of the seven planned tasks are closed by the presentation: SW-077 and SW-041. The training CSVs for SW-075 are on disk and stay out of git. Two model cards are waiting for a review: SW-076 in PR #39 and SW-080 in PR #40. SW-037 is not implemented.

## Review

The midterm presentation was given. That is the record for SW-077 and SW-041.

SW-075 asked for at least eight people besides the team. On 1 December the pilot folder held P03, P04, P05, P06, P07, P08, P09, and P10. Each file's `person_code` matches that code. Row counts are 2274, 2318, 2274, 2274, 2284, 2274, 2274, and 2270. P04, P06, and P08 wore glasses. The other five did not. Light is `iyi` on all eight. A second light condition is not in these eight files. P01 and P02 also sat. They are the team, so they are not part of the eight. P01 has two files, 27 October and 23 November. None of these CSVs are in the repository. Signed consent stays with the team.

PR #39 compares the posture rule with logistic regression, a random forest, and LightGBM on the later sitting of each person, and it compares distance the same way. The rule is ahead of the learned posture models. The confusion matrix is in that pull request.

PR #40 reads a 15-person UTA-RLDD subset, alert and drowsy only, and writes one minute row for blinks, PERCLOS, yawns, and head motion. The videos are not in the repository. Subject 45's drowsy clip has a face in about 2% of frames. That limit is visible in `frames_with_face`.

`GET /alerts` and `POST /alerts/{id}/feedback` still raise "not implemented". SW-037 remains open.

## Retro

What went well:

- Eight people besides the team sat, and the files contain numbers only.
- The posture comparison and the UTA minute table each landed as one branch and one pull request.
- The midterm presentation was given.

What we will change:

- Merge PR #39 and PR #40 in the same week they open.
- Implement SW-037 before the client depends on those endpoints.
- Write this review inside the sprint window.

## Sprint summary row

| Sprint | Planned | Done | Carried | What went well | What we will change |
| --- | --- | --- | --- | --- | --- |
| Sprint 3 | 7 | SW-077 and SW-041, by the presentation. SW-075 CSVs are on disk | SW-076, SW-080, SW-037, and this note until merged | Eight outsider sittings, two model pull requests, midterm presentation given | Merge the open model pull requests in the same week |
