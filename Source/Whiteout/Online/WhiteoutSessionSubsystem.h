#pragma once

#include "CoreMinimal.h"
#include "Engine/EngineBaseTypes.h"
#include "Interfaces/OnlineSessionInterface.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "Templates/Function.h"

#include "WhiteoutSessionSubsystem.generated.h"

class FOnlineSessionSearch;
class IOnlineSubsystem;
class UNetDriver;

/**
 * Совместная игра: создать, найти, войти, пригласить, вернуться и выйти.
 *
 * Работает через службу, которую настроил проект (например, Steam), а если её нет — по локальной сети.
 * Меню появится на этапе 9, до этого всё доступно из консоли: whiteout.Coop host | find | join 0 |
 * rejoin | invite | leave.
 */
UCLASS()
class WHITEOUT_API UWhiteoutSessionSubsystem : public UGameInstanceSubsystem
{
	GENERATED_BODY()

public:
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;

	/** Создаёт игру и открывает карту. Закрытую видят только те, кого пригласили. */
	void Host(const FString& Map, const FString& Options, bool bPrivate);
	void Find();
	void Join(int32 ResultIndex);

	/** Возвращает к последнему хосту после обрыва связи. */
	void Rejoin();
	void Invite();

	/** Хост завершает игру для всех, остальные просто выходят. */
	void Leave();

	void OnHostClosedGame();

	/** Ключ, по которому хост узнаёт вернувшегося игрока, когда Steam не подтверждает личность. */
	static FString GetReconnectToken();

private:
	IOnlineSubsystem* GetService() const;
	IOnlineSessionPtr GetSessions() const;

	void CreateSession(bool bPrivate);
	void JoinResult(const FOnlineSessionSearchResult& Result);
	void TravelTo(const FString& Address);

	/** Закрывает текущую сессию, если она есть, и затем выполняет действие. */
	void CloseSession(TFunction<void()> Then);

	void OnCreated(FName SessionName, bool bSucceeded);
	void OnFound(bool bSucceeded);
	void OnJoined(FName SessionName, EOnJoinSessionCompleteResult::Type Result);
	void OnInviteAccepted(const bool bSucceeded, const int32 LocalUser, FUniqueNetIdPtr UserId, const FOnlineSessionSearchResult& Result);
	void OnNetworkFailure(UWorld* FailedWorld, UNetDriver* Driver, ENetworkFailure::Type Failure, const FString& Details);

	static void Tell(const FText& Message);

	TSharedPtr<FOnlineSessionSearch> Search;
	FString PendingMap;
	FString PendingOptions;
	FString LastAddress;

	FDelegateHandle CreatedHandle;
	FDelegateHandle FoundHandle;
	FDelegateHandle JoinedHandle;
	FDelegateHandle InviteHandle;
	FDelegateHandle FailureHandle;
};
