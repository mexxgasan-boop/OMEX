#include "Online/WhiteoutSessionSubsystem.h"

#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "Game/WhiteoutGameMode.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Interfaces/OnlineExternalUIInterface.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Guid.h"
#include "Misc/PackageName.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "OnlineSessionSettings.h"
#include "OnlineSubsystem.h"
#include "OnlineSubsystemUtils.h"
#include "Whiteout.h"

// Ключ SEARCH_LOBBIES в одних версиях движка объявлен здесь, в других — в OnlineSessionSettings.h.
#if __has_include("Online/OnlineSessionNames.h")
#include "Online/OnlineSessionNames.h"
#endif

namespace
{
	/** Отличает наши игры от чужих: тестовый AppID 480 в Steam общий для всех разработчиков. */
	const FName GameKey(TEXT("WHITEOUT_BUILD"));
	constexpr int32 GameValue = 1;

	const FName LanService(TEXT("NULL"));
}

static FAutoConsoleCommandWithWorldAndArgs WhiteoutCoopCommand(
	TEXT("whiteout.Coop"),
	TEXT("whiteout.Coop host [private] | find | join <number> | rejoin | invite | leave"),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		UWhiteoutSessionSubsystem* Sessions = World ? UGameInstance::GetSubsystem<UWhiteoutSessionSubsystem>(World->GetGameInstance()) : nullptr;
		if (!Sessions || Args.IsEmpty())
		{
			UE_LOG(LogWhiteout, Warning, TEXT("Usage: whiteout.Coop host [private] | find | join <number> | rejoin | invite | leave"));
			return;
		}
		const FString& Action = Args[0];
		const FString Extra = Args.Num() > 1 ? Args[1] : FString();
		if (Action == TEXT("host"))
		{
			const FString StationMap = TEXT("/Whiteout/Maps/L_Station_Test");
			const bool bHasStation = FPackageName::DoesPackageExist(StationMap);
			Sessions->Host(bHasStation ? StationMap : FString(TEXT("/Engine/Maps/Entry")),
				bHasStation ? FString() : FString(TEXT("game=/Script/Whiteout.WhiteoutProtoGameMode")),
				Extra == TEXT("private"));
		}
		else if (Action == TEXT("find"))
		{
			Sessions->Find();
		}
		else if (Action == TEXT("join"))
		{
			Sessions->Join(FCString::Atoi(*Extra));
		}
		else if (Action == TEXT("rejoin"))
		{
			Sessions->Rejoin();
		}
		else if (Action == TEXT("invite"))
		{
			Sessions->Invite();
		}
		else if (Action == TEXT("leave"))
		{
			Sessions->Leave();
		}
	}));

void UWhiteoutSessionSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	FailureHandle = GEngine->OnNetworkFailure().AddUObject(this, &UWhiteoutSessionSubsystem::OnNetworkFailure);
	if (const IOnlineSessionPtr Sessions = GetSessions())
	{
		InviteHandle = Sessions->AddOnSessionUserInviteAcceptedDelegate_Handle(
			FOnSessionUserInviteAcceptedDelegate::CreateUObject(this, &UWhiteoutSessionSubsystem::OnInviteAccepted));
	}
}

void UWhiteoutSessionSubsystem::Deinitialize()
{
	if (GEngine)
	{
		GEngine->OnNetworkFailure().Remove(FailureHandle);
	}
	if (const IOnlineSessionPtr Sessions = GetSessions())
	{
		Sessions->ClearOnSessionUserInviteAcceptedDelegate_Handle(InviteHandle);
	}
	Super::Deinitialize();
}

IOnlineSubsystem* UWhiteoutSessionSubsystem::GetService() const
{
	const UWorld* World = GetGameInstance()->GetWorld();
	IOnlineSubsystem* Service = Online::GetSubsystem(World);
	return Service ? Service : Online::GetSubsystem(World, LanService);
}

IOnlineSessionPtr UWhiteoutSessionSubsystem::GetSessions() const
{
	const IOnlineSubsystem* Service = GetService();
	return Service ? Service->GetSessionInterface() : nullptr;
}

void UWhiteoutSessionSubsystem::Tell(const FText& Message)
{
	UE_LOG(LogWhiteout, Log, TEXT("%s"), *Message.ToString());
	GEngine->AddOnScreenDebugMessage(INDEX_NONE, 10.0f, FColor(220, 232, 245), Message.ToString());
}

void UWhiteoutSessionSubsystem::CloseSession(TFunction<void()> Then)
{
	const IOnlineSessionPtr Sessions = GetSessions();
	if (!Sessions || !Sessions->GetNamedSession(NAME_GameSession))
	{
		Then();
		return;
	}
	Sessions->DestroySession(NAME_GameSession, FOnDestroySessionCompleteDelegate::CreateWeakLambda(this,
		[Then](FName, bool)
		{
			Then();
		}));
}

void UWhiteoutSessionSubsystem::Host(const FString& Map, const FString& Options, bool bPrivate)
{
	PendingMap = Map;
	PendingOptions = Options;
	CloseSession([this, bPrivate]()
	{
		CreateSession(bPrivate);
	});
}

void UWhiteoutSessionSubsystem::CreateSession(bool bPrivate)
{
	const IOnlineSessionPtr Sessions = GetSessions();
	if (!Sessions)
	{
		Tell(NSLOCTEXT("Whiteout", "NoOnline", "Совместная игра недоступна: сетевая служба не запустилась."));
		return;
	}
	FOnlineSessionSettings Settings;
	Settings.NumPublicConnections = bPrivate ? 0 : AWhiteoutGameMode::MaxParticipants;
	Settings.NumPrivateConnections = bPrivate ? AWhiteoutGameMode::MaxParticipants : 0;
	Settings.bShouldAdvertise = !bPrivate;
	Settings.bAllowJoinInProgress = true;
	Settings.bAllowInvites = true;
	Settings.bAllowJoinViaPresence = !bPrivate;
	Settings.bIsLANMatch = GetService()->GetSubsystemName() == LanService;
	// Steam требует, чтобы эти два признака совпадали: игра живёт в лобби и видна друзьям.
	Settings.bUsesPresence = true;
	Settings.bUseLobbiesIfAvailable = true;
	Settings.Set(GameKey, GameValue, EOnlineDataAdvertisementType::ViaOnlineServiceAndPing);

	CreatedHandle = Sessions->AddOnCreateSessionCompleteDelegate_Handle(
		FOnCreateSessionCompleteDelegate::CreateUObject(this, &UWhiteoutSessionSubsystem::OnCreated));
	Sessions->CreateSession(0, NAME_GameSession, Settings);
}

void UWhiteoutSessionSubsystem::OnCreated(FName SessionName, bool bSucceeded)
{
	if (const IOnlineSessionPtr Sessions = GetSessions())
	{
		Sessions->ClearOnCreateSessionCompleteDelegate_Handle(CreatedHandle);
	}
	if (!bSucceeded)
	{
		Tell(NSLOCTEXT("Whiteout", "HostFailed", "Не удалось создать игру."));
		return;
	}
	const FString Options = PendingOptions.IsEmpty() ? FString(TEXT("listen")) : TEXT("listen?") + PendingOptions;
	UGameplayStatics::OpenLevel(GetGameInstance(), FName(*PendingMap), true, Options);
}

void UWhiteoutSessionSubsystem::Find()
{
	const IOnlineSessionPtr Sessions = GetSessions();
	if (!Sessions)
	{
		Tell(NSLOCTEXT("Whiteout", "NoOnline", "Совместная игра недоступна: сетевая служба не запустилась."));
		return;
	}
	Search = MakeShared<FOnlineSessionSearch>();
	Search->bIsLanQuery = GetService()->GetSubsystemName() == LanService;
	Search->MaxSearchResults = 50;
	Search->QuerySettings.Set(SEARCH_LOBBIES, true, EOnlineComparisonOp::Equals);
	Search->QuerySettings.Set(GameKey, GameValue, EOnlineComparisonOp::Equals);
	FoundHandle = Sessions->AddOnFindSessionsCompleteDelegate_Handle(
		FOnFindSessionsCompleteDelegate::CreateUObject(this, &UWhiteoutSessionSubsystem::OnFound));
	Sessions->FindSessions(0, Search.ToSharedRef());
}

void UWhiteoutSessionSubsystem::OnFound(bool bSucceeded)
{
	if (const IOnlineSessionPtr Sessions = GetSessions())
	{
		Sessions->ClearOnFindSessionsCompleteDelegate_Handle(FoundHandle);
	}
	if (!bSucceeded || !Search || Search->SearchResults.IsEmpty())
	{
		Tell(NSLOCTEXT("Whiteout", "NothingFound", "Игр не найдено."));
		return;
	}
	for (int32 Index = 0; Index < Search->SearchResults.Num(); ++Index)
	{
		const FOnlineSessionSearchResult& Result = Search->SearchResults[Index];
		const FOnlineSessionSettings& Settings = Result.Session.SessionSettings;
		const int32 Places = Settings.NumPublicConnections + Settings.NumPrivateConnections;
		const int32 Free = Result.Session.NumOpenPublicConnections + Result.Session.NumOpenPrivateConnections;
		Tell(FText::Format(NSLOCTEXT("Whiteout", "Found", "{0}: {1}, игроков {2} из {3}, задержка {4} мс"),
			Index, FText::FromString(Result.Session.OwningUserName), Places - Free, Places, Result.PingInMs));
	}
}

void UWhiteoutSessionSubsystem::Join(int32 ResultIndex)
{
	if (!Search || !Search->SearchResults.IsValidIndex(ResultIndex))
	{
		Tell(NSLOCTEXT("Whiteout", "NoSuchGame", "Такой игры в списке нет: сначала выполните поиск."));
		return;
	}
	JoinResult(Search->SearchResults[ResultIndex]);
}

void UWhiteoutSessionSubsystem::JoinResult(const FOnlineSessionSearchResult& Result)
{
	FOnlineSessionSearchResult Target = Result;
	// Найденная через Steam игра приходит с несовпадающими признаками, и вход в неё отклоняется.
	Target.Session.SessionSettings.bUsesPresence = true;
	Target.Session.SessionSettings.bUseLobbiesIfAvailable = true;
	CloseSession([this, Target]()
	{
		if (const IOnlineSessionPtr Sessions = GetSessions())
		{
			JoinedHandle = Sessions->AddOnJoinSessionCompleteDelegate_Handle(
				FOnJoinSessionCompleteDelegate::CreateUObject(this, &UWhiteoutSessionSubsystem::OnJoined));
			Sessions->JoinSession(0, NAME_GameSession, Target);
		}
	});
}

void UWhiteoutSessionSubsystem::OnInviteAccepted(const bool bSucceeded, const int32 LocalUser, FUniqueNetIdPtr UserId, const FOnlineSessionSearchResult& Result)
{
	if (bSucceeded && Result.IsValid())
	{
		JoinResult(Result);
	}
}

void UWhiteoutSessionSubsystem::OnJoined(FName SessionName, EOnJoinSessionCompleteResult::Type Result)
{
	const IOnlineSessionPtr Sessions = GetSessions();
	if (!Sessions)
	{
		return;
	}
	Sessions->ClearOnJoinSessionCompleteDelegate_Handle(JoinedHandle);
	FString Address;
	if (Result == EOnJoinSessionCompleteResult::Success && Sessions->GetResolvedConnectString(NAME_GameSession, Address))
	{
		TravelTo(Address);
		return;
	}
	Tell(Result == EOnJoinSessionCompleteResult::SessionIsFull
		? NSLOCTEXT("Whiteout", "GameFull", "В этой игре уже шесть участников.")
		: NSLOCTEXT("Whiteout", "JoinFailed", "Не удалось войти в игру."));
}

void UWhiteoutSessionSubsystem::TravelTo(const FString& Address)
{
	LastAddress = Address;
	if (APlayerController* LocalPlayer = GetGameInstance()->GetFirstLocalPlayerController())
	{
		LocalPlayer->ClientTravel(Address + TEXT("?Token=") + GetReconnectToken(), TRAVEL_Absolute);
	}
}

void UWhiteoutSessionSubsystem::Rejoin()
{
	if (LastAddress.IsEmpty())
	{
		Tell(NSLOCTEXT("Whiteout", "NowhereToReturn", "Возвращаться некуда: вы ещё не входили в чужую игру."));
		return;
	}
	TravelTo(LastAddress);
}

void UWhiteoutSessionSubsystem::Invite()
{
	const IOnlineSubsystem* Service = GetService();
	const IOnlineExternalUIPtr Overlay = Service ? Service->GetExternalUIInterface() : nullptr;
	if (!Overlay || !Overlay->ShowInviteUI(0, NAME_GameSession))
	{
		Tell(NSLOCTEXT("Whiteout", "NoInvites", "Приглашения работают только через Steam."));
	}
}

void UWhiteoutSessionSubsystem::Leave()
{
	UGameInstance* Game = GetGameInstance();
	const UWorld* World = Game->GetWorld();
	CloseSession([]() {});
	if (World->GetNetMode() == NM_ListenServer)
	{
		// Переноса игры на другой компьютер нет: сессия закрывается у всех, и каждый видит причину.
		World->GetAuthGameMode()->ReturnToMainMenuHost();
	}
	else
	{
		Game->ReturnToMainMenu();
	}
}

void UWhiteoutSessionSubsystem::OnHostClosedGame()
{
	CloseSession([]() {});
	LastAddress.Reset();
	Tell(NSLOCTEXT("Whiteout", "HostClosed", "Хост завершил игру."));
}

void UWhiteoutSessionSubsystem::OnNetworkFailure(UWorld* FailedWorld, UNetDriver* Driver, ENetworkFailure::Type Failure, const FString& Details)
{
	UE_LOG(LogWhiteout, Warning, TEXT("Network failure: %s (%s)"), ENetworkFailure::ToString(Failure), *Details);
	if (FailedWorld && FailedWorld->GetNetMode() == NM_Client)
	{
		CloseSession([]() {});
		Tell(NSLOCTEXT("Whiteout", "ConnectionLost", "Связь с хостом потеряна. Чтобы вернуться на своё место: whiteout.Coop rejoin"));
	}
	else if (Failure == ENetworkFailure::PendingConnectionFailure)
	{
		Tell(NSLOCTEXT("Whiteout", "NoAnswer", "Хост не отвечает."));
	}
}

FString UWhiteoutSessionSubsystem::GetReconnectToken()
{
	FString Token;
	if (FParse::Value(FCommandLine::Get(), TEXT("WhiteoutToken="), Token))
	{
		return Token;
	}
	const FString Storage = FPaths::ProjectSavedDir() / TEXT("WhiteoutToken.txt");
	if (!FFileHelper::LoadFileToString(Token, *Storage) || Token.Len() != 32)
	{
		Token = FGuid::NewGuid().ToString(EGuidFormats::Digits);
		FFileHelper::SaveStringToFile(Token, *Storage);
	}
	return Token;
}
