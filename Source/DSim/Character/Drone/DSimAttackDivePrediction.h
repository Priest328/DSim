#pragma once

#include "CoreMinimal.h"

// Pure XY interception geometry. False means there is no feasible intercept inside the horizon;
// the caller may aim at the current position, but must still use physical hit checks.
struct FDSimAttackDivePrediction
{
	static bool Solve(const FVector& Drone, const FVector& Bot, const FVector& BotVelocity,
		float DroneSpeed, float MaxHorizonSeconds, FVector& OutBotPosition, float& OutTimeSeconds)
	{
		OutBotPosition = Bot;
		OutTimeSeconds = 0.f;
		if (Drone.ContainsNaN() || Bot.ContainsNaN() || BotVelocity.ContainsNaN() ||
			!FMath::IsFinite(DroneSpeed) || !FMath::IsFinite(MaxHorizonSeconds) ||
			DroneSpeed <= 0.f || MaxHorizonSeconds <= 0.f) return false;
		const FVector2D R(Bot.X - Drone.X, Bot.Y - Drone.Y);
		const FVector2D V(BotVelocity.X, BotVelocity.Y);
		const double A = static_cast<double>(V.SizeSquared()) - static_cast<double>(DroneSpeed) * DroneSpeed;
		const double B = 2.0 * FVector2D::DotProduct(R, V);
		const double C = R.SizeSquared();
		double Time = -1.0;
		if (C <= 1e-12) Time = 0.0;
		else if (FMath::Abs(A) < 1e-8)
		{
			if (FMath::Abs(B) > 1e-8) Time = -C / B;
		}
		else
		{
			const double Discriminant = B * B - 4.0 * A * C;
			if (Discriminant >= 0.0)
			{
				const double Root = FMath::Sqrt(Discriminant);
				const double T1 = (-B - Root) / (2.0 * A);
				const double T2 = (-B + Root) / (2.0 * A);
				if (T1 >= 0.0) Time = T1;
				if (T2 >= 0.0 && (Time < 0.0 || T2 < Time)) Time = T2;
			}
		}
		if (!FMath::IsFinite(Time) || Time < 0.0 || Time > MaxHorizonSeconds) return false;
		OutTimeSeconds = static_cast<float>(Time);
		OutBotPosition.X += BotVelocity.X * Time;
		OutBotPosition.Y += BotVelocity.Y * Time;
		return !OutBotPosition.ContainsNaN();
	}
};
