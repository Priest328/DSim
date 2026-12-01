#pragma once

#include "DSim/AI/Training/DSimPolicyBackend.h"
#include "DSimTestPolicyBackend.generated.h"

/** Minimal policy for Agent API automation tests. */
UCLASS()
class UDSimTestPolicyBackend : public UDSimPolicyBackend
{
	GENERATED_BODY()
public:
	virtual void BeginEpisode(const FDSimStepId& Id) override { Super::BeginEpisode(Id); }
	virtual void EndEpisode(EDSimEpisodeFinishReason) override { EpisodeReward += TerminalReward; }
	float TerminalReward = 0.0f;
};
