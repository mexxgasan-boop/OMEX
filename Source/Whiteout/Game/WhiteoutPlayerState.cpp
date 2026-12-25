#include "Game/WhiteoutPlayerState.h"

#include "Net/UnrealNetwork.h"

void AWhiteoutPlayerState::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AWhiteoutPlayerState, ParticipantId);
}

void AWhiteoutPlayerState::CopyProperties(APlayerState* PlayerState)
{
	Super::CopyProperties(PlayerState);
	if (AWhiteoutPlayerState* Target = Cast<AWhiteoutPlayerState>(PlayerState))
	{
		Target->ParticipantId = ParticipantId;
	}
}
