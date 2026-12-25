#include "World/WhiteoutLamp.h"

#include "Components/PointLightComponent.h"
#include "Components/SceneComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/CollisionProfile.h"
#include "Engine/Scene.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Game/WhiteoutSettings.h"
#include "UObject/ConstructorHelpers.h"
#include "WhiteoutCore/Noise.h"
#include "World/WhiteoutGenerator.h"

AWhiteoutLamp::AWhiteoutLamp()
{
	PrimaryActorTick.bCanEverTick = true;

	Mount = CreateDefaultSubobject<USceneComponent>(TEXT("Mount"));
	SetRootComponent(Mount);

	static const ConstructorHelpers::FObjectFinder<UStaticMesh> Sphere(TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	Body = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Body"));
	Body->SetupAttachment(Mount);
	Body->SetStaticMesh(Sphere.Object);
	Body->SetRelativeScale3D(FVector(0.12f));
	Body->SetCollisionProfileName(UCollisionProfile::NoCollision_ProfileName);
	Body->SetCastShadow(false); // лампочка внутри не должна затенять собственный свет

	Light = CreateDefaultSubobject<UPointLightComponent>(TEXT("Light"));
	Light->SetupAttachment(Mount);
	Light->SetRelativeLocation(FVector(0.0f, 0.0f, -14.0f));
	Light->SetMobility(EComponentMobility::Movable);
	Light->IntensityUnits = ELightUnits::Lumens;
	Light->Intensity = 700.0f; // лампа накаливания на 60 Вт
	Light->bUseTemperature = true;
	Light->Temperature = 2500.0f;
	Light->AttenuationRadius = 1100.0f;
	Light->SourceRadius = 3.0f;
}

void AWhiteoutLamp::OnConstruction(const FTransform& Transform)
{
	Super::OnConstruction(Transform);
	UWhiteoutSettings::UseMesh(*Body, UWhiteoutSettings::Get().LampMesh);
}

void AWhiteoutLamp::BeginPlay()
{
	Super::BeginPlay();
	FullIntensity = Light->Intensity;
	// У соседних ламп разный рисунок мерцания, но на всех компьютерах он одинаковый.
	FlickerSeed = GetTypeHash(GetActorLocation());
}

void AWhiteoutLamp::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const bool bPowered = !Power || Power->IsRunning();
	Glow = FMath::FInterpTo(Glow, bPowered ? 1.0f : 0.0f, DeltaSeconds, bPowered ? 6.0f : 3.0f);

	const float Noise = Whiteout::LayeredNoise(FlickerSeed, GetWorld()->GetTimeSeconds() * 3.0);
	const float Dip = FMath::Max(0.0f, Noise) * Flicker;
	Light->SetIntensity(FullIntensity * Glow * (1.0f - Dip));
	Light->SetVisibility(Glow > 0.01f);
}
