#include "Game/WhiteoutGameState.h"

#include "Items/WhiteoutItemComponent.h"
#include "Net/UnrealNetwork.h"
#include "Weather/WhiteoutWeatherComponent.h"

AWhiteoutGameState::AWhiteoutGameState()
{
	Weather = CreateDefaultSubobject<UWhiteoutWeatherComponent>(TEXT("Weather"));
	Items = CreateDefaultSubobject<UWhiteoutItemComponent>(TEXT("Items"));
}

void AWhiteoutGameState::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AWhiteoutGameState, MissionStartTime);
}

void AWhiteoutGameState::HandleMatchHasStarted()
{
	Super::HandleMatchHasStarted();
	if (HasAuthority())
	{
		MissionStartTime = GetServerWorldTimeSeconds();
	}
}
