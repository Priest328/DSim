#pragma once

#include "DSim/AI/Training/DSimPolicyBackend.h"
#include "DSimPythonPolicyBackend.generated.h"

class UDSimWebSocketClient;

/** Nonblocking external policy. SelectAction starts one request and returns false until a validated reply arrives. */
UCLASS(BlueprintType)
class DSIM_API UDSimPythonPolicyBackend : public UDSimPolicyBackend
{
	GENERATED_BODY()
public:
	virtual void ConfigureExternal(const FString& Url, float TimeoutSeconds) override;
	virtual void SetGymControlled(bool bControlled) override { bGymControlled = bControlled; }
	virtual bool IsAsynchronous() const override { return true; }
	virtual void BeginEpisode(const FDSimStepId& Id) override;
	virtual bool SelectAction(const FDSimObservation& Observation, const FDSimActionSpec& Spec, FDSimAction& OutAction) override;
	virtual FDSimObservation GetSelectedObservation(const FDSimObservation& CurrentObservation) const override { return RequestedObservation; }
	virtual void EndEpisode(EDSimEpisodeFinishReason Reason) override;
	virtual void OnTransition(const FDSimStepResult& Result) override;
	virtual void OnEpisodeCompleted(const FDSimEpisodeResult& Result) override;
	virtual FString GetBackendName() const override { return TEXT("PythonWebSocket"); }
private:
	friend class FDSimPythonPolicyStaleReplyTest;
	void HandleConnected();
	void HandleText(const FString& Text);
	void HandleSocketFailure(const FString& Reason);
	void HandleTick();
	void Fail(const FString& Reason);
	void SendEpisodeStart();
	bool Send(const TSharedRef<class FJsonObject>& Message);
	UPROPERTY(Transient) TObjectPtr<UDSimWebSocketClient> Transport;
	FDSimStepId CurrentId;
	FDSimStepId PendingId;
	FDSimAction ReadyAction;
	FDSimActionSpec PendingSpec;
	FDSimObservation RequestedObservation;
	FString Endpoint = TEXT("ws://127.0.0.1:8765");
	float Timeout = 5.0f;
	int32 ActiveObservationVersion = 1;
	double WaitStartedAt = 0.0;
	bool bHelloAcked = false;
	bool bEpisodeStarted = false;
	bool bRequestPending = false;
	bool bReady = false;
	bool bFailed = false;
	bool bEpisodeActive = false;
	bool bGymControlled = false;
	UPROPERTY(EditAnywhere, Category="Python Policy") float GoalReward = 1.0f;
	UPROPERTY(EditAnywhere, Category="Python Policy") float BotKilledReward = -1.0f;
	UPROPERTY(EditAnywhere, Category="Python Policy") float DroneCrashedReward = 0.4f;
	UPROPERTY(EditAnywhere, Category="Python Policy") float TimeoutReward = -0.2f;
};
