#include "Game/WhiteoutGameMode.h"

#include "Character/WhiteoutCharacter.h"
#include "Character/WhiteoutConditionComponent.h"
#include "Engine/NetConnection.h"
#include "Engine/PlayerStartPIE.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Game/WhiteoutGameState.h"
#include "Game/WhiteoutHUD.h"
#include "Game/WhiteoutPlayerController.h"
#include "Game/WhiteoutPlayerState.h"
#include "GameFramework/GameSession.h"
#include "GameFramework/OnlineReplStructs.h"
#include "GameFramework/PlayerStart.h"
#include "HAL/PlatformTime.h"
#include "Items/WhiteoutItemComponent.h"
#include "Kismet/GameplayStatics.h"
#include "Weather/WhiteoutWeatherComponent.h"
#include "Whiteout.h"
#include "World/WhiteoutPickup.h"

namespace
{
	constexpr double LoadingTimeoutSeconds = 90.0;

	/** Соединение молчит дольше этого: человек, вероятно, уже вылетел, но сервер ещё не заметил. */
	constexpr double SilentConnectionSeconds = 3.0;

	bool IsConnectionAlive(const APlayerController& Player)
	{
		if (Player.IsLocalController())
		{
			return true;
		}
		const UNetConnection* Connection = Player.GetNetConnection();
		return Connection && FPlatformTime::Seconds() - Connection->LastReceiveRealtime < SilentConnectionSeconds;
	}
}

AWhiteoutGameMode::AWhiteoutGameMode()
{
	DefaultPawnClass = AWhiteoutCharacter::StaticClass();
	PlayerControllerClass = AWhiteoutPlayerController::StaticClass();
	PlayerStateClass = AWhiteoutPlayerState::StaticClass();
	GameStateClass = AWhiteoutGameState::StaticClass();
	HUDClass = AWhiteoutHUD::StaticClass();
}

void AWhiteoutGameMode::InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage)
{
	Super::InitGame(MapName, Options, ErrorMessage);
	if (GameSession)
	{
		GameSession->MaxPlayers = MaxParticipants;
	}
	ExpectedPlayers = FMath::Clamp(UGameplayStatics::GetIntOption(Options, TEXT("Players"), 1), 1, MaxParticipants);
	FixedWeather = UGameplayStatics::GetIntOption(Options, TEXT("Weather"), INDEX_NONE);
}

void AWhiteoutGameMode::InitGameState()
{
	Super::InitGameState();
	if (AWhiteoutGameState* State = GetGameState<AWhiteoutGameState>())
	{
		const Whiteout::EWeather Initial = FixedWeather == INDEX_NONE
			? Whiteout::EWeather::LightSnow
			: static_cast<Whiteout::EWeather>(FMath::Clamp(FixedWeather, 0, Whiteout::WeatherCount - 1));
		State->GetWeather().SetWeather(Initial, -30.0f, 35.0f, static_cast<uint32>(FMath::Rand()));
	}
}

FString AWhiteoutGameMode::InitNewPlayer(APlayerController* NewPlayerController, const FUniqueNetIdRepl& UniqueId, const FString& Options, const FString& Portal)
{
	// Steam подтверждает личность сам. По локальной сети узнаём человека по ключу, который он прислал.
	const bool bVerifiedId = UniqueId.IsValid() && UniqueId.GetType() != FName(TEXT("NULL"));
	const FString Token = UGameplayStatics::ParseOption(Options, TEXT("Token"));
	AssignParticipant(*NewPlayerController, bVerifiedId ? UniqueId.ToString() : Token);
	return Super::InitNewPlayer(NewPlayerController, UniqueId, Options, Portal);
}

void AWhiteoutGameMode::AssignParticipant(APlayerController& NewPlayer, const FString& Key)
{
	FWhiteoutParticipant* Participant = Key.IsEmpty() ? nullptr : Participants.FindByPredicate([&Key](const FWhiteoutParticipant& Candidate)
	{
		return Candidate.Key == Key;
	});

	APlayerController* Previous = Participant ? Participant->PlayedBy.Get() : nullptr;
	if (Previous && IsConnectionAlive(*Previous))
	{
		// Тот же ключ у человека, который сейчас в игре: это другой участник, чужого персонажа он не получит.
		UE_LOG(LogWhiteout, Warning, TEXT("Reconnect key is already in use, joining as a new participant"));
		Participant = nullptr;
	}
	else if (Previous && GameSession)
	{
		// Связь оборвалась, но сервер ещё ждёт старое соединение. Освобождаем персонажа для вернувшегося.
		RememberPlayer(*Previous);
		GameSession->KickPlayer(Previous, NSLOCTEXT("Whiteout", "Reconnected", "Вы вошли в игру заново."));
		Participant = Participants.FindByPredicate([&Key](const FWhiteoutParticipant& Candidate) { return Candidate.Key == Key; });
	}

	const bool bReturning = Participant != nullptr;
	if (!Participant)
	{
		Participant = &Participants.AddDefaulted_GetRef();
		Participant->Id = static_cast<uint32>(Participants.Num());
		Participant->Key = Key;
		if (const AWhiteoutGameState* State = GetGameState<AWhiteoutGameState>())
		{
			State->GetItems().SetCarryLimit(Participant->Id);
		}
	}
	Participant->PlayedBy = &NewPlayer;
	if (AWhiteoutPlayerState* PlayerInfo = NewPlayer.GetPlayerState<AWhiteoutPlayerState>())
	{
		PlayerInfo->SetParticipantId(Participant->Id);
	}
	UE_LOG(LogWhiteout, Log, TEXT("Participant %u %s"), Participant->Id, bReturning ? TEXT("returned") : TEXT("joined"));
}

FWhiteoutParticipant* AWhiteoutGameMode::FindParticipant(const AController* Player)
{
	return Participants.FindByPredicate([Player](const FWhiteoutParticipant& Candidate)
	{
		return Player && Candidate.PlayedBy.Get() == Player;
	});
}

void AWhiteoutGameMode::RestartPlayer(AController* NewPlayer)
{
	if (!NewPlayer)
	{
		return;
	}
	FWhiteoutParticipant* Participant = FindParticipant(NewPlayer);
	if (Participant && Participant->bHasBody)
	{
		RestartPlayerAtTransform(NewPlayer, Participant->BodyTransform);
	}
	if (!NewPlayer->GetPawn())
	{
		// Новый участник или место вернувшегося занято: обычная точка появления.
		Super::RestartPlayer(NewPlayer);
	}
	const AWhiteoutCharacter* Character = NewPlayer->GetPawn<AWhiteoutCharacter>();
	if (Character && Participant && Participant->bHasBody)
	{
		Character->GetCondition().RestoreBody(Participant->Body);
		Participant->bHasBody = false;
	}
}

void AWhiteoutGameMode::RememberPlayer(APlayerController& Leaving)
{
	FWhiteoutParticipant* Participant = FindParticipant(&Leaving);
	const AWhiteoutCharacter* Character = Leaving.GetPawn<AWhiteoutCharacter>();
	const AWhiteoutGameState* State = GetGameState<AWhiteoutGameState>();
	if (!Participant || !Character || !State)
	{
		return;
	}
	Participant->bHasBody = true;
	Participant->BodyTransform = Character->GetActorTransform();
	Participant->Body = Character->GetCondition().GetBody();

	// Канистра или ключ не должны исчезнуть вместе с ушедшим: группа не сможет продолжить.
	UWhiteoutItemComponent& Items = State->GetItems();
	const uint32 ParticipantId = Participant->Id;
	const TArray<FWhiteoutItemEntry> Entries = Items.GetEntries();
	for (const FWhiteoutItemEntry& Entry : Entries)
	{
		if (Entry.IsHeldBy(ParticipantId) && UWhiteoutItemComponent::GetInfo(Entry.Def).bShared)
		{
			AWhiteoutPickup::Drop(*GetWorld(), Items, Entry, ParticipantId, Character->GetActorLocation());
		}
	}
}

void AWhiteoutGameMode::Logout(AController* Exiting)
{
	if (FWhiteoutParticipant* Participant = FindParticipant(Exiting))
	{
		Participant->PlayedBy = nullptr;
		UE_LOG(LogWhiteout, Log, TEXT("Participant %u left"), Participant->Id);
	}
	Super::Logout(Exiting);
}

AActor* AWhiteoutGameMode::ChoosePlayerStart_Implementation(AController* Player)
{
	TArray<APlayerStart*> Starts;
	for (TActorIterator<APlayerStart> It(GetWorld()); It; ++It)
	{
		if (It->IsA<APlayerStartPIE>())
		{
			return *It; // «Играть отсюда» в редакторе
		}
		Starts.Add(*It);
	}
	const FWhiteoutParticipant* Participant = FindParticipant(Player);
	if (Starts.IsEmpty() || !Participant)
	{
		return Super::ChoosePlayerStart_Implementation(Player);
	}
	// У каждого участника своя точка, и она не зависит от порядка подключения.
	Starts.Sort([](const APlayerStart& Left, const APlayerStart& Right) { return Left.GetName() < Right.GetName(); });
	return Starts[static_cast<int32>(Participant->Id - 1) % Starts.Num()];
}

bool AWhiteoutGameMode::ReadyToStartMatch_Implementation()
{
	if (!Super::ReadyToStartMatch_Implementation())
	{
		return false;
	}
	const double Now = GetWorld()->GetRealTimeSeconds();
	if (WaitingSince < 0.0)
	{
		WaitingSince = Now;
	}
	int32 Loaded = 0;
	for (FConstPlayerControllerIterator It = GetWorld()->GetPlayerControllerIterator(); It; ++It)
	{
		APlayerController* Player = It->Get();
		if (Player && Player->HasClientLoadedCurrentWorld())
		{
			++Loaded;
		}
	}
	return Loaded >= ExpectedPlayers || (Loaded > 0 && Now - WaitingSince > LoadingTimeoutSeconds);
}

void AWhiteoutGameMode::HandleMatchHasStarted()
{
	Super::HandleMatchHasStarted();
	const AWhiteoutGameState* State = GetGameState<AWhiteoutGameState>();
	if (State && FixedWeather == INDEX_NONE)
	{
		using Whiteout::EWeather;
		State->GetWeather().RunProgram({
			{ EWeather::LightSnow, 5.0f, 60.0f },
			{ EWeather::ModerateWind, 30.0f, 60.0f },
			{ EWeather::StrongWind, 40.0f, 80.0f },
			{ EWeather::Blizzard, 40.0f, 90.0f },
			{ EWeather::ExtremeBlizzard, 30.0f, 60.0f },
			{ EWeather::Lull, 45.0f, 80.0f },
		});
	}
	UE_LOG(LogWhiteout, Log, TEXT("Mission started, participants: %d"), Participants.Num());
}
