#include "World/WhiteoutGenerator.h"

#include "Character/WhiteoutCharacter.h"
#include "Character/WhiteoutConditionComponent.h"
#include "Components/AudioComponent.h"
#include "Components/SceneComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/CollisionProfile.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Game/WhiteoutGameState.h"
#include "Game/WhiteoutSettings.h"
#include "Items/WhiteoutItemComponent.h"
#include "Net/UnrealNetwork.h"
#include "Sound/SoundAttenuation.h"
#include "Sound/SoundBase.h"
#include "UObject/ConstructorHelpers.h"

namespace
{
	/** Полный бак — примерно 80 минут игры. */
	constexpr float BurnLitresPerSecond = AWhiteoutGenerator::TankLitres / 4800.0f;

	uint8 ToByte(float Fraction)
	{
		return static_cast<uint8>(FMath::RoundToInt32(FMath::Clamp(Fraction, 0.0f, 1.0f) * 255.0f));
	}
}

AWhiteoutGenerator::AWhiteoutGenerator()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickInterval = 0.1f;
	bReplicates = true;

	Base = CreateDefaultSubobject<USceneComponent>(TEXT("Base"));
	SetRootComponent(Base);

	// Заглушка: куб размером с дизель-генератор.
	static const ConstructorHelpers::FObjectFinder<UStaticMesh> Cube(TEXT("/Engine/BasicShapes/Cube.Cube"));
	Body = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Body"));
	Body->SetupAttachment(Base);
	Body->SetStaticMesh(Cube.Object);
	Body->SetRelativeLocation(FVector(0.0f, 0.0f, 45.0f));
	Body->SetRelativeScale3D(FVector(1.3f, 0.7f, 0.9f));
	Body->SetCollisionProfileName(UCollisionProfile::BlockAllDynamic_ProfileName);

	Motor = CreateDefaultSubobject<UAudioComponent>(TEXT("Motor"));
	Motor->SetupAttachment(Base);
	Motor->bAutoActivate = false;
	FSoundAttenuationSettings Attenuation;
	Attenuation.FalloffDistance = 6000.0f;
	Motor->SetAttenuationOverrides(Attenuation);
	Motor->SetOverrideAttenuation(true);
}

void AWhiteoutGenerator::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AWhiteoutGenerator, bRunning);
	DOREPLIFETIME(AWhiteoutGenerator, FuelNet);
	DOREPLIFETIME(AWhiteoutGenerator, StartProgressNet);
	DOREPLIFETIME(AWhiteoutGenerator, Revision);
}

void AWhiteoutGenerator::OnConstruction(const FTransform& Transform)
{
	Super::OnConstruction(Transform);
	UWhiteoutSettings::UseMesh(*Body, UWhiteoutSettings::Get().GeneratorMesh);
}

void AWhiteoutGenerator::BeginPlay()
{
	Super::BeginPlay();
	if (HasAuthority())
	{
		FuelLitres = FMath::Clamp(InitialFuelLitres, 0.0f, TankLitres);
		FuelNet = ToByte(FuelLitres / TankLitres);
	}
	Motor->SetSound(UWhiteoutSettings::Load(UWhiteoutSettings::Get().GeneratorLoop));
	OnRep_Running();
}

void AWhiteoutGenerator::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!HasAuthority())
	{
		return;
	}
	if (StartTask.Advance(DeltaSeconds))
	{
		SetRunning(true);
	}
	if (bRunning)
	{
		FuelLitres = FMath::Max(0.0f, FuelLitres - BurnLitresPerSecond * DeltaSeconds);
		if (FuelLitres <= 0.0f)
		{
			SetRunning(false);
		}
	}
	FuelNet = ToByte(FuelLitres / TankLitres);
	StartProgressNet = bRunning ? 0 : ToByte(StartTask.Progress());
}

const FWhiteoutItemEntry* AWhiteoutGenerator::FindFuelFor(const AWhiteoutCharacter& User) const
{
	const AWhiteoutGameState* State = GetWorld()->GetGameState<AWhiteoutGameState>();
	const bool bHasRoom = GetFuelFraction() <= 1.0f - CanLitres / TankLitres;
	return State && bHasRoom ? State->GetItems().FindHeld(User.GetParticipantId(), EWhiteoutItem::FuelCan) : nullptr;
}

FText AWhiteoutGenerator::GetPrompt(const AWhiteoutCharacter& User) const
{
	if (FindFuelFor(User))
	{
		return NSLOCTEXT("Whiteout", "GeneratorRefuel", "Залить топливо");
	}
	if (bRunning)
	{
		return NSLOCTEXT("Whiteout", "GeneratorStop", "Заглушить генератор");
	}
	return FuelNet > 0
		? NSLOCTEXT("Whiteout", "GeneratorStart", "Удерживайте, чтобы завести генератор")
		: NSLOCTEXT("Whiteout", "GeneratorEmpty", "Бак пуст: нужна канистра");
}

FVector AWhiteoutGenerator::GetInteractionPoint() const
{
	return Body->Bounds.Origin;
}

EWhiteoutInteractResult AWhiteoutGenerator::Interact(AWhiteoutCharacter& User)
{
	const uint32 ParticipantId = User.GetParticipantId();
	if (const FWhiteoutItemEntry* Can = FindFuelFor(User))
	{
		UWhiteoutItemComponent& Items = GetWorld()->GetGameState<AWhiteoutGameState>()->GetItems();
		if (Items.ConsumeItem(Can->Id, 1, Whiteout::FHolder::Player(ParticipantId)) != Whiteout::EItemResult::Ok)
		{
			return EWhiteoutInteractResult::AlreadyDone;
		}
		FuelLitres = FMath::Min(TankLitres, FuelLitres + CanLitres);
		FuelNet = ToByte(FuelLitres / TankLitres);
		++Revision;
		return EWhiteoutInteractResult::Done;
	}
	if (bRunning)
	{
		SetRunning(false);
		return EWhiteoutInteractResult::Done;
	}
	if (FuelLitres <= 0.0f || !StartTask.Join(ParticipantId, User.GetCondition().GetHandFactor()))
	{
		return EWhiteoutInteractResult::NotPossible;
	}
	return EWhiteoutInteractResult::HoldStarted;
}

void AWhiteoutGenerator::EndHold(AWhiteoutCharacter& User)
{
	StartTask.Leave(User.GetParticipantId());
}

void AWhiteoutGenerator::SetRunning(bool bNewRunning)
{
	bRunning = bNewRunning;
	StartTask.Reset();
	++Revision;
	OnRep_Running();
}

void AWhiteoutGenerator::OnRep_Running()
{
	if (bRunning)
	{
		Motor->FadeIn(1.0f);
	}
	else
	{
		Motor->FadeOut(1.5f, 0.0f);
	}
}
