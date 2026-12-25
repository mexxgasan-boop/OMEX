#include "World/WhiteoutShelter.h"

#include "Components/BoxComponent.h"
#include "Engine/CollisionProfile.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Net/UnrealNetwork.h"
#include "Weather/WhiteoutWeatherComponent.h"
#include "WhiteoutCore/Thermal.h"
#include "World/WhiteoutDoor.h"
#include "World/WhiteoutGenerator.h"

AWhiteoutShelter::AWhiteoutShelter()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickInterval = 1.0f;
	bReplicates = true;

	Volume = CreateDefaultSubobject<UBoxComponent>(TEXT("Volume"));
	Volume->SetCollisionProfileName(UCollisionProfile::NoCollision_ProfileName);
	Volume->InitBoxExtent(FVector(300.0f, 250.0f, 140.0f));
	SetRootComponent(Volume);
}

void AWhiteoutShelter::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AWhiteoutShelter, TempDeciC);
	DOREPLIFETIME(AWhiteoutShelter, Doors);
}

void AWhiteoutShelter::Setup(AWhiteoutGenerator* Generator, AWhiteoutDoor* Door)
{
	Power = Generator;
	Doors.Reset();
	Doors.Add(Door);
}

void AWhiteoutShelter::BeginPlay()
{
	Super::BeginPlay();
	if (HasAuthority())
	{
		const FVector SizeM = Volume->GetScaledBoxExtent() * 0.02; // половина в сантиметрах -> целое в метрах
		Room.VolumeM3 = static_cast<float>(SizeM.X * SizeM.Y * SizeM.Z);
		Room.TempC = InitialTempC;
		TempDeciC = static_cast<int16>(FMath::RoundToInt32(Room.TempC * 10.0f));
	}
}

void AWhiteoutShelter::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const UWhiteoutWeatherComponent* Weather = UWhiteoutWeatherComponent::Find(GetWorld());
	if (!HasAuthority() || !Weather)
	{
		return;
	}
	const Whiteout::FWeatherSample Outside = Weather->Sample();
	Whiteout::FRoomConditions Conditions;
	Conditions.OutsideC = Outside.AirTempC;
	Conditions.WindMs = Outside.MeanWindMs;
	Conditions.OpenDoorAreaM2 = GetOpenAreaM2();
	Conditions.HeaterW = Power && Power->IsRunning() ? HeaterW : 0.0f;
	Room.Step(Conditions, DeltaSeconds, Whiteout::DefaultThermalTimeScale);
	TempDeciC = static_cast<int16>(FMath::RoundToInt32(Room.TempC * 10.0f));
}

float AWhiteoutShelter::GetOpenAreaM2() const
{
	float AreaM2 = 0.0f;
	for (const TObjectPtr<AWhiteoutDoor>& Door : Doors)
	{
		AreaM2 += Door ? Door->GetOpenAreaM2() : 0.0f;
	}
	return AreaM2;
}

float AWhiteoutShelter::GetDraftMs(float OutdoorWindMs) const
{
	return FMath::Min(4.0f, 0.15f * OutdoorWindMs * GetOpenAreaM2() / 2.0f);
}

const AWhiteoutShelter* AWhiteoutShelter::FindAt(const UWorld& World, const FVector& Point)
{
	for (TActorIterator<AWhiteoutShelter> It(&World); It; ++It)
	{
		const UBoxComponent* Box = It->Volume;
		const FVector Local = Box->GetComponentTransform().InverseTransformPosition(Point);
		const FVector Half = Box->GetUnscaledBoxExtent();
		if (FMath::Abs(Local.X) <= Half.X && FMath::Abs(Local.Y) <= Half.Y && FMath::Abs(Local.Z) <= Half.Z)
		{
			return *It;
		}
	}
	return nullptr;
}
