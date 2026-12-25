#include "Character/WhiteoutConditionComponent.h"

#include "Character/WhiteoutCharacter.h"
#include "Engine/World.h"
#include "Interaction/WhiteoutInteractionComponent.h"
#include "Net/UnrealNetwork.h"
#include "Weather/WhiteoutWeatherComponent.h"
#include "World/WhiteoutShelter.h"

namespace
{
	uint8 ToByte(float Fraction)
	{
		return static_cast<uint8>(FMath::RoundToInt32(FMath::Clamp(Fraction, 0.0f, 1.0f) * 255.0f));
	}
}

UWhiteoutConditionComponent::UWhiteoutConditionComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.TickInterval = 0.25f;
	SetIsReplicatedByDefault(true);
}

void UWhiteoutConditionComponent::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(UWhiteoutConditionComponent, Net);
}

float UWhiteoutConditionComponent::GetActivityMet() const
{
	using namespace Whiteout;
	const AWhiteoutCharacter* Person = GetOwner<AWhiteoutCharacter>();
	if (Person->GetInteraction().IsHolding())
	{
		return Activity::HardWork; // крутит стартер, откапывает дверь
	}
	const float Effort = static_cast<float>(Person->GetVelocity().Size2D()) / AWhiteoutCharacter::WalkSpeedCms;
	return FMath::Lerp(Activity::Rest, Activity::Walk, FMath::Clamp(Effort, 0.0f, 1.2f));
}

void UWhiteoutConditionComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);

	const AWhiteoutCharacter* Person = GetOwner<AWhiteoutCharacter>();
	const UWhiteoutWeatherComponent* Weather = UWhiteoutWeatherComponent::Find(GetWorld());
	if (!Person || !Person->HasAuthority() || !Weather)
	{
		return;
	}

	const Whiteout::FWeatherSample Outside = Weather->Sample();
	const AWhiteoutShelter* Shelter = AWhiteoutShelter::FindAt(*GetWorld(), Person->GetActorLocation());
	Whiteout::FThermalEnvironment Around;
	Around.AirTempC = Shelter ? Shelter->GetTempC() : Outside.AirTempC;
	Around.WindMs = Shelter ? Shelter->GetDraftMs(Outside.WindMs) : Outside.WindMs;
	Around.Snowfall = Shelter ? 0.0f : FMath::Max(Outside.Snowfall, Outside.Drift);

	const Whiteout::FThermalReport Report = Whiteout::StepThermal(Body, Around, Clothing, GetActivityMet(), DeltaTime);

	Net.CoreCentiC = static_cast<int16>(FMath::RoundToInt32(Body.CoreC * 100.0f));
	Net.Stage = static_cast<uint8>(Report.Stage);
	Net.Cause = static_cast<uint8>(Report.Cause);
	Net.Shiver = ToByte(Report.Shiver);
	Net.Speed = ToByte(Report.SpeedFactor);
	Net.Hands = ToByte(Report.HandFactor);
	Net.Wetness = ToByte(Body.Wetness);
	Net.Frostbite = ToByte(Body.Frostbite);
	Net.Energy = ToByte(Body.Energy);
	Net.bSheltered = Shelter != nullptr;
}
