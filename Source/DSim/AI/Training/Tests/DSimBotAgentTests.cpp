#include "DSim/AI/Training/Tests/DSimTestPolicyBackend.h"
#include "DSim/AI/Training/DSimBotAgentComponent.h"
#include "DSim/AI/Training/DSimBotTrainingAlgorithmComponent.h"
#include "DSim/AI/ML/DSimReinforcementLearningComp.h"
#include "GameFramework/Actor.h"
#include "Misc/CommandLine.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDSimParallelAgentIsolationTest, "DSim.Agent.ParallelIsolation",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FDSimParallelAgentIsolationTest::RunTest(const FString&)
{
	AActor* OwnerA = NewObject<AActor>(GetTransientPackage());
	AActor* OwnerB = NewObject<AActor>(GetTransientPackage());
	auto* A = NewObject<UDSimReinforcementLearningComp>(OwnerA);
	auto* B = NewObject<UDSimReinforcementLearningComp>(OwnerB);
	TestNotEqual(TEXT("Distinct algorithm objects"), A, B);
	TestNotEqual(TEXT("Distinct owners"), A->GetOwner(), B->GetOwner());
	A->SetTrainingRandomSeed(12345);
	B->SetTrainingRandomSeed(12345);
	const float FirstA = A->SampleTrainingRandomForAutomation();
	A->SampleTrainingRandomForAutomation();
	const float FirstB = B->SampleTrainingRandomForAutomation();
	TestEqual(TEXT("Interleaving does not alter another stream"), FirstA, FirstB);
	A->SetTrainingRandomSeed(12345);
	TestEqual(TEXT("Resetting seed replays sequence"), FirstA, A->SampleTrainingRandomForAutomation());
	B->SetTrainingRandomSeed(54321);
	TestNotEqual(TEXT("Different seed changes sequence"), FirstA, B->SampleTrainingRandomForAutomation());
	A->StartEpisode(1);
	B->StartEpisode(1);
	A->RecordSelectedAction(EBotAction::TowardGoal);
	A->RecordTrainingReward(0.25f);
	TestEqual(TEXT("Other action count unchanged"), B->GetCurrentEpisodeSummary().TowardGoalCount, 0);
	TestEqual(TEXT("Other reward unchanged"), B->GetCurrentEpisodeSummary().TotalReward, 0.0f);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDSimBotAgentLifecycleTest, "DSim.Agent.Lifecycle",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDSimObservationSchemaTest, "DSim.Agent.ObservationSchemas",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FDSimObservationSchemaTest::RunTest(const FString&)
{
	AActor* Owner = NewObject<AActor>(GetTransientPackage());
	auto* Agent = NewObject<UDSimBotAgentComponent>(Owner);
	Agent->SetObservationVersion(1);
	const FDSimObservation V1 = Agent->Observe();
	TestEqual(TEXT("V1 schema"), V1.SchemaVersion, 1);
	TestEqual(TEXT("V1 feature count"), V1.Values.Num(), 7);
	TestEqual(TEXT("V1 name count"), V1.FeatureNames.Num(), 7);
	Agent->SetObservationVersion(2);
	const FDSimObservation V2 = Agent->Observe();
	TestEqual(TEXT("V2 schema"), V2.SchemaVersion, 2);
	TestEqual(TEXT("V2 feature count"), V2.Values.Num(), 13);
	TestEqual(TEXT("V2 name count"), V2.FeatureNames.Num(), 13);
	TestEqual(TEXT("Unavailable cover represented explicitly"), V2.Values[10], 0.f);
	TestNull(TEXT("No stale cover target on empty owner"), Agent->GetCoverTarget());
	TestEqual(TEXT("Legacy action space remains compatible"), Agent->GetActionSpec().DiscreteActions.Num(), 3);
	for (float Value : V2.Values) TestTrue(TEXT("Finite reset observation"), FMath::IsFinite(Value));
	Agent->SetRewardSchemaVersion(1);
	TestFalse(TEXT("V1 reward selection"), Agent->UsesRewardSchemaV2());
	Agent->SetRewardSchemaVersion(2);
	TestTrue(TEXT("V2 reward selection"), Agent->UsesRewardSchemaV2());
	return true;
}

bool FDSimBotAgentLifecycleTest::RunTest(const FString&)
{
	AActor* Owner = NewObject<AActor>(GetTransientPackage());
	UDSimBotAgentComponent* Agent = NewObject<UDSimBotAgentComponent>(Owner);
	UDSimTestPolicyBackend* Backend = NewObject<UDSimTestPolicyBackend>(Agent);
	Agent->SetPolicyBackend(Backend);
	FDSimStepId Id;
	Id.Agent.RunId = 99;
	Id.Agent.PairIndex = 2;
	FDSimAction Action;
	Action.DiscreteAction = EBotAction::TowardGoal;
	int32 Callbacks = 0;
	Agent->OnTransitionCompleted.AddLambda([&](const FDSimStepResult& Result)
	{
		++Callbacks;
		TestFalse(TEXT("Action cleared before callback"), Agent->HasPendingAction());
		TestEqual(TEXT("Step advanced before callback"), Agent->GetNextStepIndex(), Result.Id.StepIndex + 1);
	});
	FDSimEpisodeResult Final;
	Agent->OnEpisodeCompleted.AddLambda([&](const FDSimEpisodeResult& Result) { Final = Result; });

	const EDSimEpisodeFinishReason Reasons[] = {
		EDSimEpisodeFinishReason::GoalReached, EDSimEpisodeFinishReason::BotKilledByDrone,
		EDSimEpisodeFinishReason::DroneCrashed, EDSimEpisodeFinishReason::Timeout,
		EDSimEpisodeFinishReason::StoppedManually, EDSimEpisodeFinishReason::ExternalPolicyError};
	for (int32 Index = 0; Index < UE_ARRAY_COUNT(Reasons); ++Index)
	{
		Id.EpisodeId = Index + 1;
		Backend->TerminalReward = 1.0f;
		Agent->BeginEpisode(Id, nullptr);
		Agent->AddReward(0.25f); // Reward before the first action is carried forward.
		TestTrue(TEXT("Action accepted"), Agent->SubmitAction(Action));
		Agent->AddReward(0.5f);
		TestTrue(TEXT("Episode finished"), Agent->FinishEpisode(Reasons[Index]));
		TestFalse(TEXT("Duplicate finish rejected"), Agent->FinishEpisode(Reasons[Index]));
		FDSimStepResult Step;
		TestTrue(TEXT("Transition delivered"), Agent->DequeueTransition(Step));
		TestEqual(TEXT("Episode ID"), Step.Id.EpisodeId, Id.EpisodeId);
		TestEqual(TEXT("Step index reset"), Step.Id.StepIndex, 0);
		TestTrue(TEXT("Reward includes terminal once"), FMath::IsNearlyEqual(Step.Reward, 1.75f));
		TestEqual(TEXT("Accepted equals completed"), Final.AcceptedActions, Final.CompletedActions);
		TestTrue(TEXT("Reward reconciled"), FMath::IsNearlyEqual(Final.TransitionReward + Final.UnassignedReward, Final.TotalReward));
		TestEqual(TEXT("Terminated flag"), Step.bTerminated, Index < 3);
		TestEqual(TEXT("Truncated flag"), Step.bTruncated, Index == 3);
		TestEqual(TEXT("Aborted flag"), Step.bAborted, Index >= 4);
		TestFalse(TEXT("No duplicate transition"), Agent->DequeueTransition(Step));
	}
	TestEqual(TEXT("One callback per accepted action"), Callbacks, static_cast<int32>(UE_ARRAY_COUNT(Reasons)));
	Id.EpisodeId = 7;
	Backend->TerminalReward = 1.0f;
	Agent->BeginEpisode(Id, nullptr);
	Agent->AddReward(0.25f);
	TestTrue(TEXT("Finish without action"), Agent->FinishEpisode(EDSimEpisodeFinishReason::Timeout));
	FDSimStepResult Unexpected;
	TestFalse(TEXT("No synthetic None transition"), Agent->DequeueTransition(Unexpected));
	TestEqual(TEXT("No action accepted"), Final.AcceptedActions, 0);
	TestTrue(TEXT("Unassigned and terminal rewards retained"), FMath::IsNearlyEqual(Final.UnassignedReward, 1.25f));
	return true;
}
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDSimScriptedPolicyTest, "DSim.Policy.ScriptedIsolation",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FDSimScriptedPolicyTest::RunTest(const FString&)
{
	const FString Original=FCommandLine::Get();
	AActor* Owner=NewObject<AActor>();
	auto* Algorithm=NewObject<UDSimReinforcementLearningComp>(Owner);
	FDSimAction Action; FDSimObservation Obs; FDSimActionSpec Spec;
	for (const auto& Fixed : {TPair<const TCHAR*, EBotAction>(TEXT("TowardGoal"), EBotAction::TowardGoal),
		TPair<const TCHAR*, EBotAction>(TEXT("TowardCover"), EBotAction::TowardCover)})
	{
		FCommandLine::Set(*(Original+FString::Printf(TEXT(" -DSimScriptedPolicy=%s"), Fixed.Key)));
		auto* FixedBackend=NewObject<UDSimCppPolicyBackend>();
		FixedBackend->Initialize(Algorithm);
		FCommandLine::Set(*Original);
		TestTrue(TEXT("Fixed scripted action available"), FixedBackend->SelectAction(Obs, Spec, Action));
		TestEqual(TEXT("Fixed script preserves action mapping"), Action.DiscreteAction, Fixed.Value);
	}
	auto* A=NewObject<UDSimCppPolicyBackend>();
	auto* B=NewObject<UDSimCppPolicyBackend>();
	FCommandLine::Set(*(Original+TEXT(" -DSimScriptedPolicy=Cycle")));
	A->Initialize(Algorithm); B->Initialize(Algorithm);
	FCommandLine::Set(*Original);
	for (int32 I=0;I<6;++I)
	{
		TestTrue(TEXT("Scripted action available"),A->SelectAction(Obs,Spec,Action));
		TestEqual(TEXT("Cycle maps to UE actions 1..3"),int32(Action.DiscreteAction),1+I%3);
	}
	B->SelectAction(Obs,Spec,Action);
	TestEqual(TEXT("Other backend's counter untouched"),int32(Action.DiscreteAction),1);
	A->BeginEpisode(FDSimStepId()); A->SelectAction(Obs,Spec,Action);
	TestEqual(TEXT("Episode reset restarts script"),int32(Action.DiscreteAction),1);
	FCommandLine::Set(*(Original+TEXT(" -DSimScriptedPolicy=CoverThenGoal")));
	auto* Tactical=NewObject<UDSimCppPolicyBackend>();
	Tactical->Initialize(Algorithm);
	FCommandLine::Set(*Original);
	for (int32 I=0;I<13;++I)
	{
		TestTrue(TEXT("Tactical scripted action available"),Tactical->SelectAction(Obs,Spec,Action));
		TestEqual(TEXT("Tactical cover-to-goal boundary"),int32(Action.DiscreteAction),I<12?2:1);
	}
	Tactical->BeginEpisode(FDSimStepId()); Tactical->SelectAction(Obs,Spec,Action);
	TestEqual(TEXT("Tactical script resets with episode"),int32(Action.DiscreteAction),2);
	FCommandLine::Set(*(Original+TEXT(" -DSimScriptedPolicy=Random -DSimScenarioSeed=6100")));
	auto* RandomA=NewObject<UDSimCppPolicyBackend>();
	auto* RandomB=NewObject<UDSimCppPolicyBackend>();
	RandomA->Initialize(Algorithm); RandomB->Initialize(Algorithm);
	FDSimStepId SeedId; SeedId.Agent.ArenaId=1; SeedId.EpisodeId=3;
	RandomA->BeginEpisode(SeedId); RandomB->BeginEpisode(SeedId);
	FCommandLine::Set(*Original);
	FDSimAction OtherAction;
	for (int32 I=0;I<32;++I)
	{
		RandomA->SelectAction(Obs,Spec,Action);
		RandomB->SelectAction(Obs,Spec,OtherAction);
		TestEqual(TEXT("Independent random streams reproduce same seed"),int32(Action.DiscreteAction),int32(OtherAction.DiscreteAction));
	}
	return true;
}
#endif
