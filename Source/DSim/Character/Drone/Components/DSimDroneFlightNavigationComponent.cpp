#include "DSim/Character/Drone/Components/DSimDroneFlightNavigationComponent.h"
#include "DSim/Character/Drone/DSimDronePawn.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

UDSimDroneFlightNavigationComponent::UDSimDroneFlightNavigationComponent()
{
	PrimaryComponentTick.bCanEverTick = false;
}

void UDSimDroneFlightNavigationComponent::ResetNavigationRuntime()
{
	LastSafeTarget = FVector::ZeroVector;
	LastAuditLocation = FVector::ZeroVector;
	bHasLastAuditLocation = false;
	LastAuditWorldTime = -1000.0;
	StuckSinceWorldTime = -1.0;
	StationarySinceWorldTime = -1.0;
}

bool UDSimDroneFlightNavigationComponent::FindSafeFlightTarget(const FVector& DesiredTarget, FVector& OutSafeTarget)
{
	AActor* Owner = GetOwner();
	if (!IsValid(Owner))
	{
		return false;
	}

	const FVector From = Owner->GetActorLocation();
	const FVector ClampedDesiredTarget = ClampAltitude(DesiredTarget);
	const double Now = GetWorld() ? GetWorld()->GetTimeSeconds() : 0.0;
	bAuditThisPlan = FParse::Param(FCommandLine::Get(), TEXT("DSimDroneNavAudit")) && Now - LastAuditWorldTime >= 5.0;
	if (bAuditThisPlan) LastAuditWorldTime = Now;
	const float AuditDisplacement = bHasLastAuditLocation ? FVector::Dist(From, LastAuditLocation) : 0.0f;
	if (bAuditThisPlan)
	{
		if (bHasLastAuditLocation && AuditDisplacement < 5.0f && FVector::Dist(From, ClampedDesiredTarget) > DroneRadius)
		{
			if (StationarySinceWorldTime < 0.0) StationarySinceWorldTime = Now;
		}
		else StationarySinceWorldTime = -1.0;
	}

	if (HasClearPath(From, ClampedDesiredTarget))
	{
		OutSafeTarget = ClampedDesiredTarget;
		LastSafeTarget = OutSafeTarget;
		if (bAuditThisPlan) UE_LOG(LogTemp, Display, TEXT("[DroneNavAudit] result=direct drone=%s from=%s target=%s displacement=%.1f stationary_seconds=%.2f"),
			*GetNameSafe(Owner), *From.ToString(), *ClampedDesiredTarget.ToString(), AuditDisplacement,
			StationarySinceWorldTime < 0.0 ? 0.0 : Now - StationarySinceWorldTime);
		StuckSinceWorldTime = -1.0;
		if (bAuditThisPlan) { LastAuditLocation = From; bHasLastAuditLocation = true; }
		return true;
	}

	const TArray<FDroneFlightCandidate> Candidates = GenerateAvoidanceCandidates(From, ClampedDesiredTarget);

	bool bFound = false;
	float BestScore = -FLT_MAX;
	FVector BestLocation = From;

	for (const FDroneFlightCandidate& Candidate : Candidates)
	{
		if (!Candidate.bHasClearPath)
		{
			continue;
		}

		if (Candidate.Score > BestScore)
		{
			BestScore = Candidate.Score;
			BestLocation = Candidate.Location;
			bFound = true;
		}
	}

	OutSafeTarget = BestLocation;
	LastSafeTarget = OutSafeTarget;
	if (bFound) StuckSinceWorldTime = -1.0;
	else if (StuckSinceWorldTime < 0.0) StuckSinceWorldTime = Now;
	if (bAuditThisPlan)
	{
		int32 Rejected = 0;
		for (const FDroneFlightCandidate& Candidate : Candidates) Rejected += !Candidate.bHasClearPath;
		UE_LOG(LogTemp, Display, TEXT("[DroneNavAudit] result=%s drone=%s from=%s target=%s safe=%s candidates=%d rejected=%d displacement=%.1f stuck_seconds=%.2f"),
			bFound ? TEXT("detour") : TEXT("no_route"), *GetNameSafe(Owner), *From.ToString(),
			*ClampedDesiredTarget.ToString(), *OutSafeTarget.ToString(), Candidates.Num(), Rejected,
			AuditDisplacement, StuckSinceWorldTime < 0.0 ? 0.0 : Now - StuckSinceWorldTime);
		LastAuditLocation = From;
		bHasLastAuditLocation = true;
	}
	return bFound;
}

bool UDSimDroneFlightNavigationComponent::HasClearPath(const FVector& From, const FVector& To) const
{
	if (!GetWorld())
	{
		return false;
	}

	FHitResult Hit;
	FCollisionQueryParams Params;
	Params.AddIgnoredActor(GetOwner());
	if (const ADSimDronePawn* Drone = Cast<ADSimDronePawn>(GetOwner()))
		Params.AddIgnoredActor(Drone->GetTargetBot());

	const bool bHit = GetWorld()->SweepSingleByChannel(
		Hit,
		From,
		To,
		FQuat::Identity,
		ObstacleTraceChannel,
		FCollisionShape::MakeSphere(DroneRadius),
		Params
	);
	if (bAuditThisPlan)
	{
		UE_LOG(LogTemp, Display, TEXT("[DroneNavAudit] channel=%d radius=%.1f from=%s to=%s blocked=%d penetration=%d actor=%s component=%s hit_time=%.3f"),
			static_cast<int32>(ObstacleTraceChannel.GetValue()), DroneRadius, *From.ToString(), *To.ToString(),
			bHit ? 1 : 0, Hit.bStartPenetrating ? 1 : 0, *GetNameSafe(Hit.GetActor()), *GetNameSafe(Hit.GetComponent()), Hit.Time);
		FCollisionObjectQueryParams Types;
		Types.AddObjectTypesToQuery(ECC_WorldStatic);
		Types.AddObjectTypesToQuery(ECC_WorldDynamic);
		TArray<FHitResult> ObjectHits;
		GetWorld()->SweepMultiByObjectType(ObjectHits, From, To, FQuat::Identity, Types,
			FCollisionShape::MakeSphere(DroneRadius), Params);
		const FHitResult* First = ObjectHits.IsEmpty() ? nullptr : &ObjectHits[0];
		UE_LOG(LogTemp, Display, TEXT("[DroneNavAudit] object_probe types=WorldStatic,WorldDynamic hits=%d first_blocking=%d first_penetration=%d actor=%s component=%s from=%s to=%s"),
			ObjectHits.Num(), First && First->bBlockingHit ? 1 : 0, First && First->bStartPenetrating ? 1 : 0,
			First ? *GetNameSafe(First->GetActor()) : TEXT("None"), First ? *GetNameSafe(First->GetComponent()) : TEXT("None"),
			*From.ToString(), *To.ToString());
	}

	return !bHit;
}

TArray<FDroneFlightCandidate> UDSimDroneFlightNavigationComponent::GenerateAvoidanceCandidates(
	const FVector& From,
	const FVector& DesiredTarget
) const
{
	TArray<FDroneFlightCandidate> Candidates;

	const FVector Direction = (DesiredTarget - From).GetSafeNormal();
	const FVector Right = FVector::CrossProduct(FVector::UpVector, Direction).GetSafeNormal();

	TArray<FVector> RawLocations;
	RawLocations.Add(DesiredTarget + Right * AvoidanceSideOffset);
	RawLocations.Add(DesiredTarget - Right * AvoidanceSideOffset);
	RawLocations.Add(DesiredTarget + FVector::UpVector * AvoidanceVerticalOffset);
	RawLocations.Add(DesiredTarget + Right * AvoidanceSideOffset + FVector::UpVector * AvoidanceVerticalOffset);
	RawLocations.Add(DesiredTarget - Right * AvoidanceSideOffset + FVector::UpVector * AvoidanceVerticalOffset);
	// Opt-in physical-flight diagnostic: far-target offsets can all intersect the same nearby trunk.
	// A short, clear lateral leg lets the normal sweep planner re-evaluate after moving around it.
	if (FParse::Param(FCommandLine::Get(), TEXT("DSimDroneLocalAvoidanceProbe")))
	{
		const FVector NearForward = Direction * FMath::Max(DroneRadius * 2.0f, AvoidanceSideOffset * 0.5f);
		RawLocations.Add(From + NearForward + Right * AvoidanceSideOffset);
		RawLocations.Add(From + NearForward - Right * AvoidanceSideOffset);
	}

	for (const FVector& RawLocation : RawLocations)
	{
		FDroneFlightCandidate Candidate;
		Candidate.Location = ClampAltitude(RawLocation);
		Candidate.bHasClearPath = HasClearPath(From, Candidate.Location);
		Candidate.Score = ScoreCandidate(From, Candidate.Location, DesiredTarget);
		Candidates.Add(Candidate);
	}

	return Candidates;
}

float UDSimDroneFlightNavigationComponent::ScoreCandidate(
	const FVector& From,
	const FVector& CandidateLocation,
	const FVector& DesiredTarget
) const
{
	const float DistanceToDesired = FVector::Dist(CandidateLocation, DesiredTarget);
	const float DistanceFromCurrent = FVector::Dist(From, CandidateLocation);
	const float AltitudePenalty = FMath::Abs(CandidateLocation.Z - DesiredTarget.Z);

	float Score = 0.f;
	Score -= DistanceToDesired * 1.0f;
	Score -= DistanceFromCurrent * 0.25f;
	Score -= AltitudePenalty * 0.15f;

	if (HasClearPath(From, CandidateLocation))
	{
		Score += 10000.f;
	}

	return Score;
}

FVector UDSimDroneFlightNavigationComponent::ClampAltitude(const FVector& Location) const
{
	FVector Result = Location;
	Result.Z = FMath::Clamp(Result.Z, MinFlightZ, MaxFlightZ);
	return Result;
}

bool UDSimDroneFlightNavigationComponent::FindAttackDiveTarget(
	AActor* TargetActor,
	FVector& OutImpactTarget,
	FHitResult& OutGroundHit
) const
{
	AActor* Owner = GetOwner();

	if (!IsValid(Owner) || !IsValid(TargetActor) || !GetWorld())
	{
		return false;
	}

	const FVector TargetLocation = TargetActor->GetActorLocation();

	const FVector GroundTraceStart = TargetLocation + FVector::UpVector * AttackGroundTraceHeight;
	const FVector GroundTraceEnd = TargetLocation - FVector::UpVector * AttackGroundTraceDepth;

	FCollisionQueryParams GroundParams;
	GroundParams.AddIgnoredActor(Owner);
	GroundParams.AddIgnoredActor(TargetActor);

	const bool bGroundHit = GetWorld()->LineTraceSingleByChannel(
		OutGroundHit,
		GroundTraceStart,
		GroundTraceEnd,
		AttackGroundTraceChannel,
		GroundParams
	);

	if (bGroundHit)
	{
		OutImpactTarget = OutGroundHit.ImpactPoint + FVector::UpVector * AttackImpactHeightOffset;
		return true;
	}

	// Fallback: якщо землю не знайшли, летимо в позицію бота.
	OutImpactTarget = TargetLocation;
	return true;
}

bool UDSimDroneFlightNavigationComponent::IsAttackDivePathClear(
	const FVector& ImpactTarget,
	AActor* AllowedTargetActor,
	FHitResult& OutBlockingHit
) const
{
	AActor* Owner = GetOwner();

	if (!IsValid(Owner) || !GetWorld())
	{
		return false;
	}

	const FVector From = Owner->GetActorLocation();

	FCollisionQueryParams Params;
	Params.AddIgnoredActor(Owner);

	const bool bHit = GetWorld()->SweepSingleByChannel(
		OutBlockingHit,
		From,
		ImpactTarget,
		FQuat::Identity,
		AttackDiveTraceChannel,
		FCollisionShape::MakeSphere(AttackDivePathRadius),
		Params
	);

	if (!bHit)
	{
		return true;
	}

	AActor* HitActor = OutBlockingHit.GetActor();

	// Якщо першим на шляху є сам бот — це валідний шлях атаки.
	if (IsValid(HitActor) && HitActor == AllowedTargetActor)
	{
		return true;
	}

	// Якщо перешкода дуже близько до кінцевої точки — це, швидше за все, земля в точці удару.
	const float DistanceFromHitToImpact = FVector::Dist(OutBlockingHit.ImpactPoint, ImpactTarget);

	if (DistanceFromHitToImpact <= AttackTerminalHitTolerance)
	{
		return true;
	}

	// Інакше це дерево, стіна, камінь або інша перешкода на траєкторії піке.
	return false;
}
