#include "Prototype/WhiteoutProtoGameMode.h"

#include "Engine/World.h"
#include "GameFramework/PlayerStart.h"
#include "Prototype/WhiteoutProtoArena.h"

void AWhiteoutProtoGameMode::InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage)
{
	Super::InitGame(MapName, Options, ErrorMessage);
	// Точки появления нужны уже при входе хоста, то есть раньше BeginPlay площадки.
	GetWorld()->SpawnActor<AWhiteoutProtoArena>();
	for (int32 Index = 0; Index < MaxParticipants; ++Index)
	{
		Starts.Add(GetWorld()->SpawnActor<APlayerStart>(AWhiteoutProtoArena::GetStartPoint(Index), FRotator::ZeroRotator));
	}
}

AActor* AWhiteoutProtoGameMode::ChoosePlayerStart_Implementation(AController* Player)
{
	const FWhiteoutParticipant* Participant = FindParticipant(Player);
	const int32 Index = Participant ? static_cast<int32>(Participant->Id - 1) : 0;
	return Starts[Index % Starts.Num()];
}
