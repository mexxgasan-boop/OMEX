#include "Prototype/WhiteoutProtoArena.h"

#include "Components/SceneComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/CollisionProfile.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Game/WhiteoutSettings.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "Net/UnrealNetwork.h"
#include "UObject/ConstructorHelpers.h"
#include "World/WhiteoutAtmosphere.h"
#include "World/WhiteoutDoor.h"
#include "World/WhiteoutGenerator.h"
#include "World/WhiteoutLamp.h"
#include "World/WhiteoutPickup.h"
#include "World/WhiteoutShelter.h"
#include "World/WhiteoutSurface.h"
#include "World/WhiteoutTracksSubsystem.h"

namespace
{
	// Домик 6 x 5 м, вход со стороны -X. Размеры совпадают с объёмом AWhiteoutShelter по умолчанию.
	constexpr double FloorZ = 10.0;
	const FVector DoorHinge(-310.0, -50.0, FloorZ);
	const FVector ShelterCenter(0.0, 0.0, FloorZ + 140.0);
	const FVector GeneratorPlace(-380.0, 420.0, 0.0);
	const FVector FuelCanPlace(-520.0, -260.0, 0.0);
	const FVector RoomLamp(0.0, 0.0, 255.0);
	const FVector PorchLamp(-345.0, 0.0, 250.0);
}

AWhiteoutProtoArena::AWhiteoutProtoArena()
{
	bReplicates = true;
	bAlwaysRelevant = true;
	NetPriority = 10.0f; // земля должна появиться у клиента раньше его персонажа

	Base = CreateDefaultSubobject<USceneComponent>(TEXT("Base"));
	SetRootComponent(Base);

	static const ConstructorHelpers::FObjectFinder<UStaticMesh> CubeAsset(TEXT("/Engine/BasicShapes/Cube.Cube"));
	UStaticMesh* Cube = CubeAsset.Object;

	Snow = AddBox(Cube, TEXT("Snow"), FVector(0.0, 0.0, -50.0), FVector(10000.0, 10000.0, 100.0));
	SnowSurface = CreateDefaultSubobject<UWhiteoutSurface>(TEXT("SnowSurface"));
	SnowSurface->Kind = EWhiteoutSurfaceKind::Snow;
	SnowSurface->TrackDepthCm = 9.0f;

	House.Add(AddBox(Cube, TEXT("Floor"), FVector(0.0, 0.0, FloorZ * 0.5), FVector(640.0, 540.0, FloorZ)));
	House.Add(AddBox(Cube, TEXT("Roof"), FVector(0.0, 0.0, 280.0), FVector(700.0, 600.0, 20.0)));
	House.Add(AddBox(Cube, TEXT("WallBack"), FVector(310.0, 0.0, 135.0), FVector(20.0, 540.0, 270.0)));
	House.Add(AddBox(Cube, TEXT("WallLeft"), FVector(0.0, -260.0, 135.0), FVector(600.0, 20.0, 270.0)));
	House.Add(AddBox(Cube, TEXT("WallRight"), FVector(0.0, 260.0, 135.0), FVector(600.0, 20.0, 270.0)));
	House.Add(AddBox(Cube, TEXT("WallFrontLeft"), FVector(-310.0, -160.0, 135.0), FVector(20.0, 220.0, 270.0)));
	House.Add(AddBox(Cube, TEXT("WallFrontRight"), FVector(-310.0, 160.0, 135.0), FVector(20.0, 220.0, 270.0)));
	House.Add(AddBox(Cube, TEXT("Lintel"), FVector(-310.0, 0.0, 245.0), FVector(20.0, 100.0, 50.0)));
}

void AWhiteoutProtoArena::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AWhiteoutProtoArena, Generator);
}

FVector AWhiteoutProtoArena::GetStartPoint(int32 Index)
{
	return FVector(-900.0, -250.0 + 100.0 * Index, 100.0);
}

UStaticMeshComponent* AWhiteoutProtoArena::AddBox(UStaticMesh* Cube, const TCHAR* BoxName, const FVector& Center, const FVector& Size)
{
	UStaticMeshComponent* Box = CreateDefaultSubobject<UStaticMeshComponent>(BoxName);
	Box->SetupAttachment(Base);
	Box->SetStaticMesh(Cube);
	Box->SetRelativeLocation(Center);
	Box->SetRelativeScale3D(Size / 100.0);
	Box->SetCollisionProfileName(UCollisionProfile::BlockAll_ProfileName);
	return Box;
}

void AWhiteoutProtoArena::Paint(UStaticMeshComponent& Part, const FLinearColor& PartColor)
{
	if (UMaterialInstanceDynamic* Material = Part.CreateDynamicMaterialInstance(0))
	{
		Material->SetVectorParameterValue(TEXT("Color"), PartColor);
	}
}

void AWhiteoutProtoArena::BeginPlay()
{
	Super::BeginPlay();
	Snow->SetPhysMaterialOverride(SnowSurface);

	if (GetNetMode() != NM_DedicatedServer)
	{
		for (UStaticMeshComponent* Part : House)
		{
			Paint(*Part, FLinearColor(0.16f, 0.17f, 0.18f));
		}
		if (UMaterialInterface* SnowMaterial = UWhiteoutSettings::Load(UWhiteoutSettings::Get().SnowGroundMaterial))
		{
			Snow->SetMaterial(0, SnowMaterial);
			if (UWhiteoutTracksSubsystem* Tracks = GetWorld()->GetSubsystem<UWhiteoutTracksSubsystem>())
			{
				Tracks->AddGround(*Snow);
			}
		}
		else
		{
			Paint(*Snow, FLinearColor(0.82f, 0.86f, 0.92f));
		}
		GetWorld()->SpawnActor<AWhiteoutAtmosphere>();
	}
	if (HasAuthority())
	{
		SpawnObjects();
	}
}

void AWhiteoutProtoArena::SpawnObjects()
{
	UWorld& World = *GetWorld();
	AWhiteoutDoor* Door = World.SpawnActor<AWhiteoutDoor>(DoorHinge, FRotator::ZeroRotator);
	Generator = World.SpawnActor<AWhiteoutGenerator>(GeneratorPlace, FRotator::ZeroRotator);
	AWhiteoutShelter* Shelter = World.SpawnActor<AWhiteoutShelter>(ShelterCenter, FRotator::ZeroRotator);
	if (Shelter)
	{
		Shelter->Setup(Generator, Door);
	}
	World.SpawnActor<AWhiteoutPickup>(FuelCanPlace, FRotator::ZeroRotator);
	OnRep_Generator();
}

void AWhiteoutProtoArena::OnRep_Generator()
{
	if (!Generator || GetNetMode() == NM_DedicatedServer)
	{
		return;
	}
	for (const FVector& Place : { RoomLamp, PorchLamp })
	{
		if (AWhiteoutLamp* Lamp = GetWorld()->SpawnActor<AWhiteoutLamp>(Place, FRotator::ZeroRotator))
		{
			Lamp->SetPower(Generator);
		}
	}
}
