#include "Misc/AutomationTest.h"
#include "DSim/AI/Training/DSimSynchronizedQCore.h"
#include <limits>

#if WITH_DEV_AUTOMATION_TESTS

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDSimSynchronizedQCoreTest, "DSim.Learning.SynchronizedQCore",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDSimSynchronizedQTerminalBarrierTest, "DSim.Learning.SynchronizedQTerminalBarrier",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDSimSynchronizedQDefensiveContractTest, "DSim.Learning.SynchronizedQDefensiveContract",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FDSimSynchronizedQDefensiveContractTest::RunTest(const FString& Parameters)
{
	(void)Parameters;
	FDSimSynchronizedQCore Core;
	TestFalse(TEXT("Empty collector configuration rejected"), Core.Configure({}, 1, 0.3f, 0.95f));
	TestFalse(TEXT("Zero barrier interval rejected"), Core.Configure({0}, 0, 0.3f, 0.95f));
	TestFalse(TEXT("Invalid learning rate rejected"), Core.Configure({0}, 1, 1.1f, 0.95f));
	TestFalse(TEXT("Invalid discount rejected"), Core.Configure({0}, 1, 0.3f, -0.1f));
	TestFalse(TEXT("Negative arena rejected"), Core.Configure({-1}, 1, 0.3f, 0.95f));
	TestTrue(TEXT("Valid isolated collector configured"), Core.Configure({0}, 1, 0.3f, 0.95f));
	TMap<int32, TArray<float>> InvalidTable;
	InvalidTable.Add(7, {1.0f, 2.0f});
	TestFalse(TEXT("Wrong action cardinality rejected"), Core.InstallTable(InvalidTable, 1, 0));
	InvalidTable[7] = {1.0f, std::numeric_limits<float>::quiet_NaN(), 0.0f};
	TestFalse(TEXT("Nonfinite Q rejected"), Core.InstallTable(InvalidTable, 1, 0));
	InvalidTable[7] = {0.0f, 2.0f, 1.0f};
	TestFalse(TEXT("Negative policy version rejected"), Core.InstallTable(InvalidTable, -1, 0));
	TestTrue(TEXT("Valid three-action table loaded"), Core.InstallTable(InvalidTable, 2, 5));
	TestEqual(TEXT("Loaded policy version"), Core.GetPolicyVersion(), 2);
	TestEqual(TEXT("Loaded update count"), Core.GetAppliedTransitions(), int64(5));
	TestFalse(TEXT("Second table load rejected"), Core.InstallTable(InvalidTable, 3, 5));
	FRandomStream Random(123);
	EBotAction Action = EBotAction::None;
	TestTrue(TEXT("Greedy action selected"), Core.SelectAction(0, 7, 0.0f, Random, Action));
	TestEqual(TEXT("Greedy selects highest Q"), Action, EBotAction::TowardCover);
	TestFalse(TEXT("Unknown arena cannot select"), Core.SelectAction(1, 7, 0.0f, Random, Action));
	TestFalse(TEXT("Invalid epsilon rejected"), Core.SelectAction(0, 7, 1.1f, Random, Action));
	FDSimSyncQTransition Transition;
	Transition.PairIndex = 0; Transition.EpisodeId = 1; Transition.StepIndex = 0;
	Transition.State = 7; Transition.NextState = 8; Transition.Action = EBotAction::None;
	TestFalse(TEXT("None action rejected"), Core.Record(Transition, 1.0));
	Transition.Action = EBotAction::TowardGoal;
	Transition.Reward = std::numeric_limits<float>::quiet_NaN();
	TestFalse(TEXT("Nonfinite reward rejected"), Core.Record(Transition, 1.0));
	Transition.Reward = 0.25f;
	TestTrue(TEXT("Valid transition recorded"), Core.Record(Transition, 1.0));
	TestTrue(TEXT("Collector blocked at quota"), Core.IsBlocked(0));
	TestFalse(TEXT("Blocked collector cannot select"), Core.SelectAction(0, 7, 0.0f, Random, Action));
	TestTrue(TEXT("One-barrier commit"), Core.Synchronize(2.0));
	TestEqual(TEXT("Exactly one additional update"), Core.GetAppliedTransitions(), int64(6));
	TestFalse(TEXT("Unknown arena cannot report time"), Core.SetSimulationSeconds(1, 0.1));
	TestFalse(TEXT("Nonfinite simulated time rejected"), Core.SetSimulationSeconds(0, std::numeric_limits<double>::quiet_NaN()));
	TestTrue(TEXT("Finite simulated time accepted"), Core.SetSimulationSeconds(0, 0.5));
	TestFalse(TEXT("Simulated time cannot move backward"), Core.SetSimulationSeconds(0, 0.4));
	TestFalse(TEXT("Skipped episode completion rejected"), Core.CompleteEpisode(0, 3, 3.0));
	TestFalse(TEXT("Unknown arena cannot finish"), Core.FinishCollector(1, 3.0));
	TestTrue(TEXT("Collector can finish"), Core.FinishCollector(0, 3.0));
	TestFalse(TEXT("Collector cannot finish twice"), Core.FinishCollector(0, 4.0));
	TestFalse(TEXT("Finished collector rejects actions"), Core.SelectAction(0, 7, 0.0f, Random, Action));
	return true;
}

bool FDSimSynchronizedQTerminalBarrierTest::RunTest(const FString& Parameters)
{
	(void)Parameters;
	FDSimSynchronizedQCore Core;
	TestTrue(TEXT("Toy MDP configured"), Core.Configure({0, 1}, 1, 0.5f, 0.95f));
	TestEqual(TEXT("Goal terminal bonus"), FDSimSynchronizedQCore::TerminalReward(EDSimEpisodeFinishReason::GoalReached), 1.0f);
	TestEqual(TEXT("Death terminal penalty"), FDSimSynchronizedQCore::TerminalReward(EDSimEpisodeFinishReason::BotKilledByDrone), -1.0f);
	TestEqual(TEXT("Drone crash terminal bonus"), FDSimSynchronizedQCore::TerminalReward(EDSimEpisodeFinishReason::DroneCrashed), 0.4f);
	TestEqual(TEXT("Timeout terminal penalty"), FDSimSynchronizedQCore::TerminalReward(EDSimEpisodeFinishReason::Timeout), -0.2f);
	TestEqual(TEXT("Manual stop is not natural terminal"), FDSimSynchronizedQCore::TerminalReward(EDSimEpisodeFinishReason::StoppedManually), 0.0f);
	FDSimSyncQTransition First;
	First.PairIndex = 0; First.EpisodeId = 1; First.StepIndex = 1;
	First.State = 10; First.Action = EBotAction::TowardGoal;
	First.NextState = 11; First.Reward = 1.0f; First.bTerminal = true;
	TestTrue(TEXT("Terminal reward included before recording at barrier"), Core.Record(First, 1.0));
	TestFalse(TEXT("Barrier waits for second arena"), Core.CanSynchronize());
	FDSimSyncQTransition Second = First;
	Second.PairIndex = 1; Second.State = 11; Second.Reward = 2.0f;
	TestTrue(TEXT("Other arena terminal accepted"), Core.Record(Second, 2.0));
	TestTrue(TEXT("Barrier ready"), Core.CanSynchronize());
	TestTrue(TEXT("Barrier commits once"), Core.Synchronize(3.0));
	// State 10 must not bootstrap from state 11 even though state 11 is
	// updated in the same barrier; terminal Q is exactly alpha * reward.
	TestTrue(TEXT("Terminal update excludes bootstrap"),
		FMath::IsNearlyEqual(Core.GetGlobalQ(10, EBotAction::TowardGoal), 0.5f));
	TestTrue(TEXT("Second terminal reward applied once"),
		FMath::IsNearlyEqual(Core.GetGlobalQ(11, EBotAction::TowardGoal), 1.0f));
	TestEqual(TEXT("Two unique accepted transitions, two updates"), Core.GetAppliedTransitions(), int64(2));
	TestEqual(TEXT("Per-arena committed count zero"), Core.GetCollector(0)->CommittedUpdates, int64(1));
	TestEqual(TEXT("Per-arena committed count one"), Core.GetCollector(1)->CommittedUpdates, int64(1));
	TestEqual(TEXT("Stable first committed action id"), Core.GetLastCommittedBatch()[0].PairIndex, 0);
	TestEqual(TEXT("Stable second committed action id"), Core.GetLastCommittedBatch()[1].PairIndex, 1);
	TestFalse(TEXT("No duplicate barrier"), Core.CanSynchronize());
	return true;
}

bool FDSimSynchronizedQCoreTest::RunTest(const FString& Parameters)
{
	(void)Parameters;
	FDSimSynchronizedQCore Core;
	TestFalse(TEXT("Reject duplicate arena ids"), Core.Configure({0, 0}, 2, 0.5f, 0.95f));
	TestTrue(TEXT("Two collectors configured"), Core.Configure({0, 1}, 2, 0.5f, 0.95f));
	FDSimSyncQTransition A;
	A.PairIndex = 0; A.EpisodeId = 1; A.StepIndex = 1; A.State = 7;
	A.Action = EBotAction::TowardGoal; A.Reward = 1.0f; A.bTerminal = true;
	TestTrue(TEXT("First accepted"), Core.Record(A, 1.0));
	TestTrue(TEXT("Simulation progress recorded"), Core.SetSimulationSeconds(0, 0.5));
	TestFalse(TEXT("Simulation time cannot move backward"), Core.SetSimulationSeconds(0, 0.4));
	TestFalse(TEXT("Duplicate rejected"), Core.Record(A, 1.1));
	A.StepIndex = 2;
	TestFalse(TEXT("Next action after terminal rejected"), Core.Record(A, 1.2));
	A.EpisodeId = 2; A.StepIndex = 1; A.Reward = 2.0f;
	TestTrue(TEXT("Reset preserves pending buffer"), Core.Record(A, 2.0));
	TestTrue(TEXT("Collector zero waits at quota"), Core.IsBlocked(0));
	TestFalse(TEXT("Other collector can continue"), Core.IsBlocked(1));
	TestFalse(TEXT("Cannot synchronize early"), Core.CanSynchronize());
	TestEqual(TEXT("Snapshot remains initial before barrier"), Core.GetPolicyQ(0, 7, EBotAction::TowardGoal), 0.0f);
	A.PairIndex = 1; A.EpisodeId = 1; A.Reward = 3.0f;
	TestTrue(TEXT("Second collector first"), Core.Record(A, 3.0));
	A.EpisodeId = 2; A.Reward = 4.0f;
	TestTrue(TEXT("Second collector second"), Core.Record(A, 4.0));
	TestTrue(TEXT("Barrier ready"), Core.CanSynchronize());
	TestTrue(TEXT("Barrier applied"), Core.Synchronize(5.0));
	TestEqual(TEXT("Four updates applied once"), Core.GetAppliedTransitions(), int64(4));
	TestEqual(TEXT("Policy version one"), Core.GetPolicyVersion(), 1);
	TestEqual(TEXT("Both snapshots version one"), Core.GetCollector(0)->PolicyVersion, Core.GetCollector(1)->PolicyVersion);
	TestTrue(TEXT("Deterministic ordered Q"), FMath::IsNearlyEqual(Core.GetGlobalQ(7, EBotAction::TowardGoal), 2.9375f));
	TestTrue(TEXT("Snapshots match global"), FMath::IsNearlyEqual(Core.GetPolicyQ(0, 7, EBotAction::TowardGoal), Core.GetPolicyQ(1, 7, EBotAction::TowardGoal)));
	TestTrue(TEXT("Wait measured"), Core.GetCollector(0)->TotalWaitSeconds >= 3.0);
	TestFalse(TEXT("No double apply"), Core.Synchronize(6.0));
	TestTrue(TEXT("Finished collector accepted"), Core.FinishCollector(1, 7.0));
	A.PairIndex = 0; A.EpisodeId = 3; A.StepIndex = 1; A.Reward = 1.0f;
	TestTrue(TEXT("Continuing collector first"), Core.Record(A, 8.0));
	TestFalse(TEXT("Not ready while unfinished collector below quota"), Core.CanSynchronize());
	TestTrue(TEXT("Early finish flushes partial buffer"), Core.FinishCollector(0, 9.0));
	TestTrue(TEXT("Partial final barrier ready"), Core.CanSynchronize());
	TestTrue(TEXT("Partial final barrier applied"), Core.Synchronize(10.0));
	TestEqual(TEXT("All five updates applied"), Core.GetAppliedTransitions(), int64(5));
	FDSimObservation Observation;
	Observation.SchemaVersion = 2;
	Observation.Values.Init(0.0f, 13);
	Observation.Values[0] = 0.15f;
	Observation.Values[10] = 1.0f;
	int32 State = 0;
	TestTrue(TEXT("V2 state accepts finite observations"), FDSimSynchronizedQCore::StateFromObservation(Observation, State));
	const int32 BaselineState = State;
	int32 ProtectedV1 = INDEX_NONE, ExposedV2 = INDEX_NONE, ProtectedV2 = INDEX_NONE;
	TestTrue(TEXT("Threat state accepts exposed observation"),
		FDSimSynchronizedQCore::StateFromObservation(Observation, ExposedV2, 2));
	Observation.Values[12] = 1.0f;
	TestTrue(TEXT("V1 accepts protected observation"),
		FDSimSynchronizedQCore::StateFromObservation(Observation, ProtectedV1, 1));
	TestTrue(TEXT("V2 accepts protected observation"),
		FDSimSynchronizedQCore::StateFromObservation(Observation, ProtectedV2, 2));
	TestEqual(TEXT("V1 aliases protected and exposed observations"), ProtectedV1, BaselineState);
	TestNotEqual(TEXT("V2 separates protected and exposed observations"), ProtectedV2, ExposedV2);
	// Recorded Run_11605, episode 1, finalized observations at steps 2 and 30.
	// These physically different observations collided in the 30-episode v1 study.
	FDSimObservation RecordedExposed = Observation;
	RecordedExposed.Values = {0.318331f, 0.049825f, -0.051669f, 0.049825f, 0.159528f,
		-0.366812f, 1.0f, 0.019448f, -0.010534f, 0.022117f, 1.0f, 0.071779f, 0.0f};
	FDSimObservation RecordedProtected = Observation;
	RecordedProtected.Values = {0.320599f, 0.053831f, 0.078066f, -0.009855f, -0.213408f,
		-0.056037f, 1.0f, 0.110715f, -0.066528f, 0.129166f, 1.0f, 0.078686f, 1.0f};
	int32 RecordedExposedV1 = INDEX_NONE, RecordedProtectedV1 = INDEX_NONE;
	int32 RecordedExposedV2 = INDEX_NONE, RecordedProtectedV2 = INDEX_NONE;
	TestTrue(TEXT("Recorded exposed v1 key"), FDSimSynchronizedQCore::StateFromObservation(RecordedExposed, RecordedExposedV1, 1));
	TestTrue(TEXT("Recorded protected v1 key"), FDSimSynchronizedQCore::StateFromObservation(RecordedProtected, RecordedProtectedV1, 1));
	TestTrue(TEXT("Recorded exposed v2 key"), FDSimSynchronizedQCore::StateFromObservation(RecordedExposed, RecordedExposedV2, 2));
	TestTrue(TEXT("Recorded protected v2 key"), FDSimSynchronizedQCore::StateFromObservation(RecordedProtected, RecordedProtectedV2, 2));
	TestEqual(TEXT("Recorded v1 alias"), RecordedExposedV1, RecordedProtectedV1);
	TestNotEqual(TEXT("Recorded v2 separation"), RecordedExposedV2, RecordedProtectedV2);
	int32 ExposedB=INDEX_NONE, ProtectedB=INDEX_NONE, ExposedC=INDEX_NONE, ProtectedC=INDEX_NONE;
	int32 ExposedD=INDEX_NONE, ProtectedD=INDEX_NONE;
	TestTrue(TEXT("Recorded exposed B"), FDSimSynchronizedQCore::StateFromObservation(RecordedExposed, ExposedB, 3));
	TestTrue(TEXT("Recorded protected B"), FDSimSynchronizedQCore::StateFromObservation(RecordedProtected, ProtectedB, 3));
	TestTrue(TEXT("Recorded exposed C"), FDSimSynchronizedQCore::StateFromObservation(RecordedExposed, ExposedC, 4));
	TestTrue(TEXT("Recorded protected C"), FDSimSynchronizedQCore::StateFromObservation(RecordedProtected, ProtectedC, 4));
	TestTrue(TEXT("Recorded exposed D"), FDSimSynchronizedQCore::StateFromObservation(RecordedExposed, ExposedD, 5));
	TestTrue(TEXT("Recorded protected D"), FDSimSynchronizedQCore::StateFromObservation(RecordedProtected, ProtectedD, 5));
	TestNotEqual(TEXT("B separates recorded cover alias"), ExposedB, ProtectedB);
	TestNotEqual(TEXT("D separates recorded cover alias"), ExposedD, ProtectedD);
	TestEqual(TEXT("B retains v1 X bin"), (ExposedB >> 10) & 255, (RecordedExposedV1 >> 16) - 16256);
	TestEqual(TEXT("C retains v1 Y bin"), (ExposedC >> 7) & 255, ((RecordedExposedV1 >> 1) & 32767) - 16256);
	TestTrue(TEXT("B key bounded"), ExposedB >= 0 && ExposedB < (1 << 18));
	TestTrue(TEXT("C key bounded"), ExposedC >= 0 && ExposedC < (1 << 23));
	TestTrue(TEXT("D key bounded"), ExposedD >= 0 && ExposedD < (1 << 24));
	FDSimObservation OutsideDomain=RecordedExposed;
	OutsideDomain.Values[0]=1.29f;
	int32 OverflowKey=INDEX_NONE;
	TestFalse(TEXT("New packed domain rejects overflow"), FDSimSynchronizedQCore::StateFromObservation(OutsideDomain, OverflowKey, 5));
	Observation.Values[9] = 0.25f;
	int32 FartherCoverV2 = INDEX_NONE;
	TestTrue(TEXT("V2 accepts changed cover distance"),
		FDSimSynchronizedQCore::StateFromObservation(Observation, FartherCoverV2, 2));
	TestEqual(TEXT("V2 omits cover destination distance"), FartherCoverV2, ProtectedV2);
	Observation.Values[9] = 0.0f;
	Observation.Values[12] = 0.0f;
	Observation.Values[6] = 1.0f;
	Observation.Values[2] = 0.02f;
	int32 ThreatState = INDEX_NONE;
	TestTrue(TEXT("Threat-aware state accepts V2"), FDSimSynchronizedQCore::StateFromObservation(Observation, ThreatState, 2));
	TestTrue(TEXT("Threat-aware state bounded"), ThreatState >= 0 && ThreatState < 16384);
	int32 OtherState = INDEX_NONE;
	Observation.Values[2] = 0.30f;
	TestTrue(TEXT("Far drone state"), FDSimSynchronizedQCore::StateFromObservation(Observation, OtherState, 2));
	TestNotEqual(TEXT("Drone distance separates states"), ThreatState, OtherState);
	TestTrue(TEXT("Legacy state still parses"), FDSimSynchronizedQCore::StateFromObservation(Observation, OtherState));
	TestEqual(TEXT("Legacy state ignores drone distance"), OtherState, BaselineState);
	Observation.Values[2] = -0.02f;
	TestTrue(TEXT("Drone bearing state"), FDSimSynchronizedQCore::StateFromObservation(Observation, OtherState, 2));
	TestNotEqual(TEXT("Drone bearing separates states"), ThreatState, OtherState);
	TestFalse(TEXT("Unknown state version rejected"), FDSimSynchronizedQCore::StateFromObservation(Observation, OtherState, 6));
	Observation.SchemaVersion = 1;
	Observation.Values.SetNum(7);
	TestFalse(TEXT("Threat-aware state requires observation V2"), FDSimSynchronizedQCore::StateFromObservation(Observation, OtherState, 2));
	Observation.SchemaVersion = 2;
	Observation.Values.SetNum(13);
	Observation.Values[0] = std::numeric_limits<float>::quiet_NaN();
	TestFalse(TEXT("NaN observation rejected"), FDSimSynchronizedQCore::StateFromObservation(Observation, State));
	FDSimSynchronizedQCore EpisodeCore;
	TestTrue(TEXT("Episode barrier configured"), EpisodeCore.ConfigureEpisodes({0, 1}, 1, 0.5f, 0.95f));
	FDSimSyncQTransition E;
	E.PairIndex=0; E.EpisodeId=1; E.StepIndex=1; E.State=7; E.Action=EBotAction::TowardGoal; E.Reward=1; E.bTerminal=true;
	TestTrue(TEXT("First episode transition"), EpisodeCore.Record(E, 1.0));
	TestTrue(TEXT("First episode completed"), EpisodeCore.CompleteEpisode(0, 1, 2.0));
	TestTrue(TEXT("Episode barrier blocks first collector"), EpisodeCore.IsBlocked(0));
	TestFalse(TEXT("Second collector still active"), EpisodeCore.IsBlocked(1));
	E.PairIndex=1;
	TestTrue(TEXT("Second episode transition"), EpisodeCore.Record(E, 3.0));
	TestTrue(TEXT("Second episode completed"), EpisodeCore.CompleteEpisode(1, 1, 4.0));
	TestTrue(TEXT("Episode barrier ready"), EpisodeCore.CanSynchronize());
	TestTrue(TEXT("Episode barrier applied"), EpisodeCore.Synchronize(5.0));
	TestEqual(TEXT("Two episode transitions applied"), EpisodeCore.GetAppliedTransitions(), int64(2));
	TestFalse(TEXT("No empty second episode barrier"), EpisodeCore.CanSynchronize());
	FDSimSynchronizedQCore TwoEpisodeCore;
	TestTrue(TEXT("Two-episode interval configured"), TwoEpisodeCore.ConfigureEpisodes({0, 1}, 2, 0.5f, 0.95f));
	for (int32 Episode = 1; Episode <= 3; ++Episode)
	{
		for (int32 Pair = 0; Pair < 2; ++Pair)
		{
			FDSimSyncQTransition T;
			T.PairIndex = Pair; T.EpisodeId = Episode; T.StepIndex = 0;
			T.State = 70 + Episode; T.NextState = 71 + Episode;
			T.Action = EBotAction::TowardGoal; T.Reward = 1.0f; T.bTerminal = true;
			TestTrue(TEXT("Interval transition recorded"), TwoEpisodeCore.Record(T, Episode * 10.0 + Pair));
			TestTrue(TEXT("Interval episode completed"), TwoEpisodeCore.CompleteEpisode(Pair, Episode, Episode * 10.0 + Pair + 0.5));
			if (Episode == 1) TestFalse(TEXT("Collector continues below episode quota"), TwoEpisodeCore.IsBlocked(Pair));
			if (Episode == 2) TestTrue(TEXT("Collector blocks at episode quota"), TwoEpisodeCore.IsBlocked(Pair));
		}
		if (Episode == 1) TestFalse(TEXT("No early episode barrier"), TwoEpisodeCore.CanSynchronize());
		if (Episode == 2) TestTrue(TEXT("Full episode barrier applied"), TwoEpisodeCore.Synchronize(25.0));
	}
	for (int32 Pair = 0; Pair < 2; ++Pair)
		TestTrue(TEXT("Collector finished with partial episode interval"), TwoEpisodeCore.FinishCollector(Pair, 35.0));
	TestTrue(TEXT("Final partial episode barrier ready"), TwoEpisodeCore.CanSynchronize());
	TestTrue(TEXT("Final partial episode barrier applied"), TwoEpisodeCore.Synchronize(36.0));
	TestEqual(TEXT("All interval transitions committed once"), TwoEpisodeCore.GetAppliedTransitions(), int64(6));
	FDSimSynchronizedQCore NaturalBoundaryCore;
	TestTrue(TEXT("Natural-boundary core configured"), NaturalBoundaryCore.ConfigureEpisodes({0}, 1, 0.5f, 0.95f));
	FDSimSyncQTransition Pending;
	Pending.PairIndex=0; Pending.EpisodeId=1; Pending.State=7; Pending.NextState=8;
	Pending.Action=EBotAction::TowardGoal; Pending.Reward=0.1f;
	for (int32 Step = 0; Step < 8; ++Step)
	{
		Pending.StepIndex=Step;
		Pending.bTerminal=Step == 7;
		TestTrue(TEXT("Episode transition accepted before boundary"), NaturalBoundaryCore.Record(Pending, 10.0 + Step));
		TestFalse(TEXT("Episode mode does not interrupt an active episode"), NaturalBoundaryCore.IsBlocked(0));
		TestFalse(TEXT("Episode mode does not publish early"), NaturalBoundaryCore.CanSynchronize());
	}
	TestTrue(TEXT("Natural episode boundary recorded"), NaturalBoundaryCore.CompleteEpisode(0, 1, 20.0));
	TestTrue(TEXT("Natural episode boundary blocks next policy decision"), NaturalBoundaryCore.IsBlocked(0));
	TestTrue(TEXT("Natural episode boundary synchronizes"), NaturalBoundaryCore.Synchronize(21.0));
	TestEqual(TEXT("All episode transitions updated once"), NaturalBoundaryCore.GetAppliedTransitions(), int64(8));
	FDSimSynchronizedQCore Reordered;
	TestTrue(TEXT("Reordered core configured"), Reordered.Configure({0, 1}, 1, 0.5f, 0.95f));
	E.PairIndex=1; E.Reward=3;
	TestTrue(TEXT("Reverse callback first"), Reordered.Record(E, 1.0));
	E.PairIndex=0; E.Reward=1;
	TestTrue(TEXT("Reverse callback second"), Reordered.Record(E, 2.0));
	TestTrue(TEXT("Reverse order barrier"), Reordered.Synchronize(3.0));
	TestTrue(TEXT("Sorted update order independent of callback order"),
		FMath::IsNearlyEqual(Reordered.GetGlobalQ(7, EBotAction::TowardGoal), 1.75f));
	TMap<int32, TArray<float>> Snapshot = Reordered.GetGlobalTable();
	FDSimSynchronizedQCore Restored;
	TestTrue(TEXT("Checkpoint target configured"), Restored.Configure({0, 1}, 1, 0.5f, 0.95f));
	TestTrue(TEXT("Table and policy metadata restored"), Restored.InstallTable(Snapshot, Reordered.GetPolicyVersion(), Reordered.GetAppliedTransitions()));
	TestEqual(TEXT("Restored version"), Restored.GetPolicyVersion(), Reordered.GetPolicyVersion());
	TestTrue(TEXT("Restored Q"), FMath::IsNearlyEqual(Restored.GetPolicyQ(0, 7, EBotAction::TowardGoal), 1.75f));
	FRandomStream Arena0(6100 ^ 0x4D595DF4);
	FRandomStream Arena1(6100 ^ (0x4D595DF4 + 131));
	FRandomStream Arena0Replay(6100 ^ 0x4D595DF4);
	const float First0 = Arena0.FRand();
	const float First1 = Arena1.FRand();
	TestTrue(TEXT("Policy RNG streams differ"), !FMath::IsNearlyEqual(First0, First1));
	TestEqual(TEXT("Arena zero first draw reproducible"), First0, Arena0Replay.FRand());
	Arena1.FRand(); Arena1.FRand();
	TestEqual(TEXT("Arena one draws do not change arena zero"), Arena0.FRand(), Arena0Replay.FRand());
	return true;
}

#endif
