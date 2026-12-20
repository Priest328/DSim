#pragma once

#include "CoreMinimal.h"

// Fixed-clock AttackDive V2 correction deadlines are relative to the attack's
// first engine frame, so wall-clock pacing and accumulated WorldTime rounding
// cannot move a correction by one simulation step.
struct FDSimAttackDiveCorrectionSchedule
{
	uint64 StartFrame = 0;
	uint64 NextFrame = 0;
	uint64 CorrectionIndex = 0;
	uint32 IntervalFrames = 0;

	void Reset()
	{
		StartFrame = NextFrame = CorrectionIndex = 0;
		IntervalFrames = 0;
	}

	void Initialize(uint64 CurrentFrame, int32 FixedFPS, float IntervalSeconds)
	{
		Reset();
		if (FixedFPS <= 0 || !FMath::IsFinite(IntervalSeconds) || IntervalSeconds <= 0.f) return;
		StartFrame = CurrentFrame;
		IntervalFrames = static_cast<uint32>(FMath::Max(1, FMath::RoundToInt(IntervalSeconds * FixedFPS)));
		NextFrame = StartFrame + IntervalFrames;
	}

	bool IsEnabled() const { return IntervalFrames > 0; }
	bool IsDue(uint64 CurrentFrame) const { return IsEnabled() && CurrentFrame >= NextFrame; }

	void Consume(uint64 CurrentFrame)
	{
		if (!IsDue(CurrentFrame)) return;
		CorrectionIndex = (CurrentFrame - StartFrame) / IntervalFrames;
		NextFrame = StartFrame + (CorrectionIndex + 1) * IntervalFrames;
	}
};
