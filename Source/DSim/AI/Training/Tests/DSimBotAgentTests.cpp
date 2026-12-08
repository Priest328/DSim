#include "DSim/AI/Training/Tests/DSimTestPolicyBackend.h"
#include "DSim/AI/Training/DSimBotAgentComponent.h"
#include "GameFramework/Actor.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDSimBotAgentLifecycleTest, "DSim.Agent.Lifecycle",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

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
#endif
