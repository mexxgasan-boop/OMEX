#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameMode.h"
#include "WhiteoutCore/Thermal.h"

#include "WhiteoutGameMode.generated.h"

/** Что сервер помнит об участнике, даже когда человек отключился. */
struct FWhiteoutParticipant
{
	uint32 Id = 0;
	/** SteamID или, в игре по локальной сети, ключ компьютера. Пусто — узнать человека не получится. */
	FString Key;
	/** Кто играет за участника сейчас. */
	TWeakObjectPtr<APlayerController> PlayedBy;
	bool bHasBody = false;
	FTransform BodyTransform;
	Whiteout::FThermalBody Body;
};

/**
 * Правила игры; существует только на сервере.
 *
 * Параметры адреса карты:
 *   ?Players=N   не начинать, пока не загрузятся N участников (но не дольше 90 секунд)
 *   ?Weather=K   начальная погода 0-6; погодная программа при этом выключена
 *   ?Token=XXX   ключ, по которому вернувшийся игрок получает своего персонажа (локальная сеть)
 */
UCLASS()
class WHITEOUT_API AWhiteoutGameMode : public AGameMode
{
	GENERATED_BODY()

public:
	static constexpr int32 MaxParticipants = 6;

	AWhiteoutGameMode();

	virtual void InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage) override;
	virtual void InitGameState() override;
	virtual void RestartPlayer(AController* NewPlayer) override;
	virtual void Logout(AController* Exiting) override;

	/** Запоминает тело уходящего игрока и оставляет в мире общие вещи, которые он нёс. */
	void RememberPlayer(APlayerController& Leaving);

	const TArray<FWhiteoutParticipant>& GetParticipants() const { return Participants; }

	// Движок хранит ушедших игроков по-своему. Здесь это делают Participants: они переживают
	// и сохранение, и повторный вход, а две независимые копии состояния — путь к дублям.
	virtual void AddInactivePlayer(APlayerState* PlayerState, APlayerController* PC) override {}
	virtual bool FindInactivePlayer(APlayerController* PC) override { return false; }

protected:
	virtual FString InitNewPlayer(APlayerController* NewPlayerController, const FUniqueNetIdRepl& UniqueId, const FString& Options, const FString& Portal) override;
	virtual AActor* ChoosePlayerStart_Implementation(AController* Player) override;
	virtual bool ReadyToStartMatch_Implementation() override;
	virtual void HandleMatchHasStarted() override;

	FWhiteoutParticipant* FindParticipant(const AController* Player);

private:
	void AssignParticipant(APlayerController& NewPlayer, const FString& Key);

	TArray<FWhiteoutParticipant> Participants;
	int32 ExpectedPlayers = 1;
	int32 FixedWeather = INDEX_NONE;
	double WaitingSince = -1.0;
};
