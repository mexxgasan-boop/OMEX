#include "Character/WhiteoutFeetComponent.h"

#include "AnimationRuntime.h"
#include "Character/WhiteoutCharacter.h"
#include "CollisionQueryParams.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/HitResult.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "Game/WhiteoutSettings.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Kismet/GameplayStatics.h"
#include "PhysicalMaterials/PhysicalMaterial.h"
#include "ReferenceSkeleton.h"
#include "Sound/SoundAttenuation.h"
#include "Sound/SoundBase.h"
#include "World/WhiteoutSurface.h"
#include "World/WhiteoutTracksSubsystem.h"

namespace
{
	constexpr float StepLengthCm = 72.0f;
	constexpr float HalfStanceCm = 11.0f;

	/** Середина подошвы впереди щиколотки. */
	constexpr float SoleCenterCm = 8.0f;

	void LoadSounds(const TArray<TSoftObjectPtr<USoundBase>>& Paths, TArray<TObjectPtr<USoundBase>>& Sounds)
	{
		for (const TSoftObjectPtr<USoundBase>& Path : Paths)
		{
			if (USoundBase* Wave = UWhiteoutSettings::Load(Path))
			{
				Sounds.Add(Wave);
			}
		}
	}
}

UWhiteoutFeetComponent::UWhiteoutFeetComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
	// После анимации: положение костей уже окончательное для этого кадра.
	PrimaryComponentTick.TickGroup = TG_PostUpdateWork;

	Feet[0].Ankle = TEXT("foot_l");
	Feet[0].Toe = TEXT("ball_l");
	Feet[0].bLeft = true;
	Feet[1].Ankle = TEXT("foot_r");
	Feet[1].Toe = TEXT("ball_r");
}

void UWhiteoutFeetComponent::BeginPlay()
{
	Super::BeginPlay();
	if (GetNetMode() == NM_DedicatedServer)
	{
		SetComponentTickEnabled(false);
		return;
	}
	Attenuation = NewObject<USoundAttenuation>(this);
	Attenuation->Attenuation.FalloffDistance = 1800.0f;
	LoadSounds(UWhiteoutSettings::Get().StepsSnow, SnowSounds);
	LoadSounds(UWhiteoutSettings::Get().StepsMetal, HardSounds);

	const AWhiteoutCharacter* Person = GetOwner<AWhiteoutCharacter>();
	LastPlace = Person->GetActorLocation();
	if (const USkeletalMesh* Body = Person->GetMesh()->GetSkeletalMeshAsset())
	{
		const FReferenceSkeleton& Bones = Body->GetRefSkeleton();
		bHasSkeleton = true;
		for (FFoot& Foot : Feet)
		{
			const int32 AnkleIndex = Bones.FindBoneIndex(Foot.Ankle);
			if (AnkleIndex == INDEX_NONE || Bones.FindBoneIndex(Foot.Toe) == INDEX_NONE)
			{
				bHasSkeleton = false;
				break;
			}
			Foot.SoleOffsetCm = static_cast<float>(FAnimationRuntime::GetComponentSpaceTransformRefPose(Bones, AnkleIndex).GetLocation().Z);
		}
	}
}

void UWhiteoutFeetComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
	const AWhiteoutCharacter* Person = GetOwner<AWhiteoutCharacter>();
	if (!Person->GetCharacterMovement()->IsMovingOnGround())
	{
		Feet[0].Contact.Lift();
		Feet[1].Contact.Lift();
		LastPlace = Person->GetActorLocation();
		return;
	}
	if (bHasSkeleton)
	{
		StepBySkeleton(Feet[0]);
		StepBySkeleton(Feet[1]);
	}
	else
	{
		StepByDistance();
	}
}

void UWhiteoutFeetComponent::StepBySkeleton(FFoot& Foot)
{
	const USkeletalMeshComponent* Body = GetOwner<AWhiteoutCharacter>()->GetMesh();
	const FVector Ankle = Body->GetSocketLocation(Foot.Ankle);
	FHitResult Ground;
	if (!FindGround(Ankle, Ground))
	{
		Foot.Contact.Lift();
		return;
	}
	const float HeightCm = static_cast<float>(Ankle.Z - Ground.ImpactPoint.Z) - Foot.SoleOffsetCm;
	if (!Foot.Contact.Update(HeightCm))
	{
		return;
	}
	const FVector Forward = (Body->GetSocketLocation(Foot.Toe) - Ankle).GetSafeNormal2D();
	Ground.ImpactPoint += Forward * SoleCenterCm;
	Touch(Ground, static_cast<float>(Forward.Rotation().Yaw), Foot.bLeft);
}

void UWhiteoutFeetComponent::StepByDistance()
{
	const AWhiteoutCharacter* Person = GetOwner<AWhiteoutCharacter>();
	const FVector Place = Person->GetActorLocation();
	const FVector Moved = Place - LastPlace;
	LastPlace = Place;
	WalkedCm += static_cast<float>(Moved.Size2D());
	if (WalkedCm < StepLengthCm)
	{
		return;
	}
	WalkedCm = 0.0f;
	const float YawDeg = static_cast<float>(Moved.Rotation().Yaw);
	const FVector Side = FRotator(0.0f, YawDeg + 90.0f, 0.0f).Vector() * (bNextLeft ? -HalfStanceCm : HalfStanceCm);
	FHitResult Ground;
	if (FindGround(Place + Side - FVector(0.0f, 0.0f, Person->GetSimpleCollisionHalfHeight()), Ground))
	{
		Touch(Ground, YawDeg, bNextLeft);
	}
	bNextLeft = !bNextLeft;
}

bool UWhiteoutFeetComponent::FindGround(const FVector& Above, FHitResult& Ground) const
{
	FCollisionQueryParams Query;
	Query.AddIgnoredActor(GetOwner());
	Query.bReturnPhysicalMaterial = true;
	return GetWorld()->LineTraceSingleByChannel(Ground, Above + FVector(0.0f, 0.0f, 40.0f), Above - FVector(0.0f, 0.0f, 60.0f), ECC_Visibility, Query);
}

void UWhiteoutFeetComponent::Touch(const FHitResult& Ground, float YawDeg, bool bLeft)
{
	const UWhiteoutSurface* Surface = UWhiteoutSurface::From(Ground);
	UWhiteoutTracksSubsystem* Tracks = GetWorld()->GetSubsystem<UWhiteoutTracksSubsystem>();
	if (Tracks && Surface && Surface->TrackDepthCm > 0.0f)
	{
		Tracks->AddTrack(Ground.ImpactPoint, YawDeg, Surface->TrackDepthCm, bLeft);
	}

	const TArray<TObjectPtr<USoundBase>>& Variants = Surface && Surface->IsSnow() ? SnowSounds : HardSounds;
	if (Variants.IsEmpty())
	{
		return;
	}
	// Никогда не повторяем один и тот же звук дважды подряд: ухо сразу слышит «пулемёт».
	int32 Choice = FMath::RandHelper(Variants.Num());
	if (Choice == LastSound)
	{
		Choice = (Choice + 1) % Variants.Num();
	}
	LastSound = Choice;
	const float Speed = static_cast<float>(GetOwner()->GetVelocity().Size2D());
	const float Loudness = FMath::GetMappedRangeValueClamped(FVector2f(0.0f, AWhiteoutCharacter::WalkSpeedCms), FVector2f(0.3f, 0.8f), Speed);
	UGameplayStatics::PlaySoundAtLocation(this, Variants[Choice], Ground.ImpactPoint, Loudness, FMath::FRandRange(0.95f, 1.05f), 0.0f, Attenuation);
}
