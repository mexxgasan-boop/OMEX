#include "World/WhiteoutDoor.h"

#include "Components/AudioComponent.h"
#include "Components/SceneComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/CollisionProfile.h"
#include "Engine/StaticMesh.h"
#include "Game/WhiteoutSettings.h"
#include "Net/UnrealNetwork.h"
#include "Sound/SoundAttenuation.h"
#include "Sound/SoundBase.h"
#include "UObject/ConstructorHelpers.h"

namespace
{
	constexpr float SwingDegPerSecond = 130.0f;
}

AWhiteoutDoor::AWhiteoutDoor()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.bStartWithTickEnabled = false;
	bReplicates = true;

	Frame = CreateDefaultSubobject<USceneComponent>(TEXT("Frame"));
	SetRootComponent(Frame);

	Hinge = CreateDefaultSubobject<USceneComponent>(TEXT("Hinge"));
	Hinge->SetupAttachment(Frame);

	// Заглушка: куб, растянутый до полотна 1 x 2,1 м.
	static const ConstructorHelpers::FObjectFinder<UStaticMesh> Cube(TEXT("/Engine/BasicShapes/Cube.Cube"));
	Leaf = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Leaf"));
	Leaf->SetupAttachment(Hinge);
	Leaf->SetStaticMesh(Cube.Object);
	Leaf->SetRelativeLocation(FVector(0.0f, 50.0f, 105.0f));
	Leaf->SetRelativeScale3D(FVector(0.06f, 1.0f, 2.1f));
	Leaf->SetCollisionProfileName(UCollisionProfile::BlockAllDynamic_ProfileName);

	Sound = CreateDefaultSubobject<UAudioComponent>(TEXT("Sound"));
	Sound->SetupAttachment(Frame);
	Sound->SetRelativeLocation(FVector(0.0f, 50.0f, 110.0f));
	Sound->bAutoActivate = false;
	FSoundAttenuationSettings Attenuation;
	Attenuation.FalloffDistance = 2500.0f;
	Sound->SetAttenuationOverrides(Attenuation);
	Sound->SetOverrideAttenuation(true);
}

void AWhiteoutDoor::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AWhiteoutDoor, Moves);
}

void AWhiteoutDoor::OnConstruction(const FTransform& Transform)
{
	Super::OnConstruction(Transform);
	UWhiteoutSettings::UseMesh(*Leaf, UWhiteoutSettings::Get().DoorMesh);
}

void AWhiteoutDoor::BeginPlay()
{
	Super::BeginPlay();
	OpenSound = UWhiteoutSettings::Load(UWhiteoutSettings::Get().DoorOpen);
	CloseSound = UWhiteoutSettings::Load(UWhiteoutSettings::Get().DoorClose);
	// Тот, кто вошёл позже, видит дверь сразу в нужном положении, без звука и движения.
	AngleDeg = IsOpen() ? OpenAngleDeg : 0.0f;
	ApplyAngle();
}

FText AWhiteoutDoor::GetPrompt(const AWhiteoutCharacter& User) const
{
	return IsOpen()
		? NSLOCTEXT("Whiteout", "DoorClose", "Закрыть дверь")
		: NSLOCTEXT("Whiteout", "DoorOpen", "Открыть дверь");
}

FVector AWhiteoutDoor::GetInteractionPoint() const
{
	// Середина проёма: точка не двигается вместе с полотном, иначе открытую дверь было бы не достать.
	return GetActorTransform().TransformPosition(FVector(0.0f, 50.0f, 100.0f));
}

EWhiteoutInteractResult AWhiteoutDoor::Interact(AWhiteoutCharacter& User)
{
	++Moves;
	StartMoving();
	return EWhiteoutInteractResult::Done;
}

void AWhiteoutDoor::OnRep_Moves()
{
	if (HasActorBegunPlay())
	{
		StartMoving();
	}
}

void AWhiteoutDoor::StartMoving()
{
	if (USoundBase* Wave = IsOpen() ? OpenSound : CloseSound)
	{
		Sound->SetSound(Wave);
		Sound->Play();
	}
	SetActorTickEnabled(true);
}

void AWhiteoutDoor::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const float Target = IsOpen() ? OpenAngleDeg : 0.0f;
	AngleDeg = FMath::FInterpConstantTo(AngleDeg, Target, DeltaSeconds, SwingDegPerSecond);
	ApplyAngle();
	if (FMath::IsNearlyEqual(AngleDeg, Target))
	{
		SetActorTickEnabled(false);
	}
}

void AWhiteoutDoor::ApplyAngle()
{
	Hinge->SetRelativeRotation(FRotator(0.0f, AngleDeg, 0.0f));
	// Движущееся полотно не толкает людей: на сервере и у клиента оно в разных местах,
	// и персонажа дёргало бы поправками. Преграда — только закрытая дверь.
	Leaf->SetCollisionResponseToChannel(ECC_Pawn, AngleDeg < 1.0f ? ECR_Block : ECR_Ignore);
	Leaf->SetCollisionResponseToChannel(ECC_Camera, ECR_Ignore);
}
