#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "DSim/AI/Training/DSimAgentTypes.h"
#include "DSimBotAgentComponent.generated.h"

class UDSimBotTrainingAlgorithmComponent;
class UDSimPolicyBackend;
class ADSimCoverActor;

DECLARE_MULTICAST_DELEGATE_OneParam(FDSimTransitionCompleted, const FDSimStepResult&);
DECLARE_MULTICAST_DELEGATE_OneParam(FDSimEpisodeCompleted, const FDSimEpisodeResult&);

/** Game-thread episode and transition boundary for the bot. No world advancement occurs here. */
UCLASS(ClassGroup=(DSim), meta=(BlueprintSpawnableComponent))
class DSIM_API UDSimBotAgentComponent : public UActorComponent
{
	GENERATED_BODY()
friend class FDSimCoverRewardTest;
public:
	UDSimBotAgentComponent();
	void BeginEpisode(const FDSimStepId& InitialId, UDSimBotTrainingAlgorithmComponent* InAlgorithm);
	void SetPolicyBackend(UDSimPolicyBackend* InBackend);
	FDSimTransitionCompleted OnTransitionCompleted;
	FDSimEpisodeCompleted OnEpisodeCompleted;
	bool DequeueTransition(FDSimStepResult& OutResult);
	bool RequestAction(FDSimAction& OutAction);
	void SetGoalPosition(const FVector& Goal);
	bool SubmitAction(const FDSimAction& Action);
	void AddReward(float Reward);
	bool CompleteTransition();
	bool FinishEpisode(EDSimEpisodeFinishReason Reason);
	UDSimPolicyBackend* GetConfiguredBackend() const { return ConfiguredBackend; }
	FDSimObservation Observe() const;
	void SetObservationVersion(int32 Version) { ObservationVersion = Version; }
	void SetStableCoverEnabled(bool bEnabled) { bStableCoverEnabled = bEnabled; }
	bool UsesStableCover() const { return bStableCoverEnabled; }
	void SetRewardSchemaVersion(int32 Version) { RewardSchemaVersion = Version; }
	bool UsesRewardSchemaV2() const { return RewardSchemaVersion == 2; }
	int32 GetRewardSchemaVersion() const { return RewardSchemaVersion; }
	ADSimCoverActor* GetCoverTarget() const;
	bool WasCoverReached() const { return bCoverReached; }
	FDSimActionSpec GetActionSpec() const;
	bool IsEpisodeActive() const { return bEpisodeActive; }
	bool UsesAsynchronousPolicy() const;
	void SetDecisionPaused(bool bPaused);
	void SetBrainPaused(bool bPaused);
	const FDSimEpisodeResult& GetLastEpisodeResult() const { return LastEpisodeResult; }
	bool HasPendingAction() const { return bActionPending; }
	int32 GetNextStepIndex() const { return CurrentId.StepIndex; }
	int32 GetPairIndex() const { return CurrentId.Agent.PairIndex; }

private:
	void PublishTransition(const FDSimAction& Action, EDSimEpisodeFinishReason Reason);
	bool SubmitActionWithObservation(const FDSimAction& Action, const FDSimObservation& StartObservation);
	void HandlePolicyFailure(const FString& Reason);
	UPROPERTY(Transient) TObjectPtr<UDSimPolicyBackend> Backend;
	UPROPERTY(Transient) TObjectPtr<UDSimPolicyBackend> ConfiguredBackend;
	TArray<FDSimStepResult> CompletedTransitions;
	FDSimStepId CurrentId;
	FDSimObservation PendingObservation;
	FDSimAction PendingAction;
	FDSimEpisodeResult LastEpisodeResult;
	int32 TowardGoalCount = 0;
	int32 TowardCoverCount = 0;
	int32 RandomMoveCount = 0;
	float LastPublishedReward = 0.0f;
	float TransitionReward = 0.0f;
	int32 AcceptedActions = 0;
	int32 CompletedActions = 0;
	int32 DiagnosticTransitionsEvicted = 0;
	static constexpr int32 MaxDiagnosticTransitions = 256;
	bool bEpisodeActive = false;
	bool bActionPending = false;
	int32 ObservationVersion = 1;
	int32 RewardSchemaVersion = 1;
	bool bStableCoverEnabled = false;
	mutable TWeakObjectPtr<ADSimCoverActor> CoverTarget;
	mutable int32 CoverPathCheckedStep = INDEX_NONE;
	bool bCoverReached = false;
	bool bCoverRewardIssued = false;
	bool bCoverActionActive = false;
	FVector ActionStartPosition = FVector::ZeroVector;
	mutable int32 CoverObservationCalls = 0;
	mutable double CoverObservationMilliseconds = 0.0;
	mutable double CoverObservationMaxMilliseconds = 0.0;
	mutable int32 CoverPathQueries = 0;
};
