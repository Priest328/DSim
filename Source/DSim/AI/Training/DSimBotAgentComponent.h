#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "DSim/AI/Training/DSimAgentTypes.h"
#include "DSimBotAgentComponent.generated.h"

class UDSimBotTrainingAlgorithmComponent;
class UDSimPolicyBackend;

DECLARE_MULTICAST_DELEGATE_OneParam(FDSimTransitionCompleted, const FDSimStepResult&);

/** Game-thread episode and transition boundary for the bot. No world advancement occurs here. */
UCLASS(ClassGroup=(DSim), meta=(BlueprintSpawnableComponent))
class DSIM_API UDSimBotAgentComponent : public UActorComponent
{
	GENERATED_BODY()
public:
	UDSimBotAgentComponent();
	void BeginEpisode(const FDSimStepId& InitialId, UDSimBotTrainingAlgorithmComponent* InAlgorithm);
	void SetPolicyBackend(UDSimPolicyBackend* InBackend);
	FDSimTransitionCompleted OnTransitionCompleted;
	bool DequeueTransition(FDSimStepResult& OutResult);
	bool RequestAction(FDSimAction& OutAction);
	bool SubmitAction(const FDSimAction& Action);
	void AddReward(float Reward);
	bool CompleteTransition();
	bool FinishEpisode(EDSimEpisodeFinishReason Reason);
	FDSimObservation Observe() const;
	FDSimActionSpec GetActionSpec() const;
	bool IsEpisodeActive() const { return bEpisodeActive; }

private:
	void PublishTransition(const FDSimAction& Action, EDSimEpisodeFinishReason Reason);
	UPROPERTY(Transient) TObjectPtr<UDSimPolicyBackend> Backend;
	UPROPERTY(Transient) TObjectPtr<UDSimPolicyBackend> ConfiguredBackend;
	TArray<FDSimStepResult> CompletedTransitions;
	FDSimStepId CurrentId;
	FDSimObservation PendingObservation;
	FDSimAction PendingAction;
	float LastPublishedReward = 0.0f;
	int32 AcceptedActions = 0;
	int32 CompletedActions = 0;
	bool bEpisodeActive = false;
	bool bActionPending = false;
};
