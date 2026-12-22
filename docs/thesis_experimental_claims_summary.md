# Thesis experimental claims: overnight protocol

The primary paced training series is a prospective experiment. It does not
inherit performance or learning claims from earlier uncapped engineering runs.
Equal natural episode counts are not equal numbers of environment transitions.
The five development evaluation EpisodeSeeds have an existing empty-Q
GoalReached ceiling, so compare return, duration and actions with the scripted
controls, and report variability across independently trained models.

Only runs that pass independent raw artifact checks may be reported as complete.
The controller's generated `Saved/ThesisOvernight/morning_report.json` separates
complete and incomplete attempts. Exact full-process resume is unavailable;
checkpoints are for frozen evaluation and inspection. Final holdout EpisodeSeeds
19900 and 29900 remain unused by this protocol.
