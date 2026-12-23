#pragma once

#include "CoreMinimal.h"
#include "UObject/Object.h"
#include "DSim/AI/Training/DSimAgentTypes.h"
#include "DSimPolicyBackend.generated.h"

class UDSimBotTrainingAlgorithmComponent;
class ADSimSimulationManager;
DECLARE_MULTICAST_DELEGATE_OneParam(FDSimPolicyFailure, const FString&);

/** Policy interface. The agent owns the episode boundary and transition delivery. */
UCLASS(Abstract)
class DSIM_API UDSimPolicyBackend : public UObject
{
	GENERATED_BODY()
public:
	virtual void BeginEpisode(const FDSimStepId& Id) { EpisodeReward = 0.0f; }
	virtual void ConfigureExternal(const FString& Url, float TimeoutSeconds) {}
	virtual void SetGymControlled(bool bControlled) {}
	virtual bool IsAsynchronous() const { return false; }
	virtual FString GetBackendName() const { return GetClass()->GetName(); }
	virtual void SetGoalPosition(const FVector& Goal) {}
	virtual bool SelectAction(const FDSimObservation& Observation, const FDSimActionSpec& Spec, FDSimAction& OutAction) { return false; }
	// Async policies may have received this observation before the action reply arrived.
	virtual FDSimObservation GetSelectedObservation(const FDSimObservation& CurrentObservation) const { return CurrentObservation; }
	virtual void RecordAction(const FDSimAction& Action) {}
	virtual void AddReward(float Reward) { EpisodeReward += Reward; }
	virtual float GetEpisodeReward() const { return EpisodeReward; }
	virtual void EndEpisode(EDSimEpisodeFinishReason Reason) {}
	// Called synchronously for every completed action before diagnostic history is trimmed.
	virtual void OnTransition(const FDSimStepResult& Result) {}
	virtual void OnEpisodeCompleted(const FDSimEpisodeResult& Result) {}
	virtual bool AllowsLegacyNone() const { return false; }
	FDSimPolicyFailure OnFailure;
protected:
	float EpisodeReward = 0.0f;
};

UCLASS()
class DSIM_API UDSimCppPolicyBackend : public UDSimPolicyBackend
{
	GENERATED_BODY()
public:
	void Initialize(UDSimBotTrainingAlgorithmComponent* InAlgorithm);
	virtual void BeginEpisode(const FDSimStepId& Id) override;
	virtual void SetGoalPosition(const FVector& Goal) override;
	virtual bool SelectAction(const FDSimObservation& Observation, const FDSimActionSpec& Spec, FDSimAction& OutAction) override;
	virtual void RecordAction(const FDSimAction& Action) override;
	virtual void AddReward(float Reward) override;
	virtual float GetEpisodeReward() const override;
	virtual void EndEpisode(EDSimEpisodeFinishReason Reason) override;
	virtual void OnTransition(const FDSimStepResult& Result) override;
	virtual void OnEpisodeCompleted(const FDSimEpisodeResult& Result) override;
	virtual bool AllowsLegacyNone() const override { return true; }
private:
	UPROPERTY(Transient) TObjectPtr<UDSimBotTrainingAlgorithmComponent> Algorithm;
	FString ScriptedPolicy;
	int32 ScriptedStep=0;
	FRandomStream ScriptedRandomStream;
	bool bTacticalTDV1 = false;
	bool bTacticalSarsaV1 = false;
	bool bTacticalDoubleQV1 = false;
	bool bTacticalEpisodicV1 = false;
	int32 TacticalStateEncodingVersion = 1;
	bool bTacticalDecisionTrace = false;
	bool bTacticalPending = false;
	FDSimStepResult TacticalPending;
	FDSimObservation TacticalSelectedObservation;
	EBotAction TacticalSelectedAction = EBotAction::None;
	bool bTacticalActionAccepted = false;
	FDSimStepId TacticalCurrentId;
};

/** Opt-in collector: all Q updates are owned by the manager's central learner. */
UCLASS()
class DSIM_API UDSimSynchronizedQPolicyBackend : public UDSimPolicyBackend
{
	GENERATED_BODY()
public:
	void Initialize(ADSimSimulationManager* InManager, int32 InPairIndex);
	virtual void BeginEpisode(const FDSimStepId& Id) override;
	virtual FString GetBackendName() const override { return TEXT("Synchronized_Q_Learning"); }
	virtual bool SelectAction(const FDSimObservation& Observation, const FDSimActionSpec& Spec, FDSimAction& OutAction) override;
	virtual void RecordAction(const FDSimAction& Action) override;
	virtual void EndEpisode(EDSimEpisodeFinishReason Reason) override;
	virtual void OnTransition(const FDSimStepResult& Result) override;
	virtual void OnEpisodeCompleted(const FDSimEpisodeResult& Result) override;
private:
	UPROPERTY(Transient) TObjectPtr<ADSimSimulationManager> Manager;
	int32 PairIndex = INDEX_NONE;
	bool bPendingTransition = false;
	FDSimStepResult PendingTransition;
	int32 CurrentDecisionVersion = 0;
	int32 PendingDecisionVersion = 0;
	FDSimStepId CurrentId;
};
