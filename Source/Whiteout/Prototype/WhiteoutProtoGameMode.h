#pragma once

#include "CoreMinimal.h"
#include "Game/WhiteoutGameMode.h"

#include "WhiteoutProtoGameMode.generated.h"

/**
 * Сетевой прототип. Правила те же, что в игре, а площадка строится на пустой карте движка:
 *   /Engine/Maps/Entry?listen?game=/Script/Whiteout.WhiteoutProtoGameMode?Players=2
 */
UCLASS()
class WHITEOUT_API AWhiteoutProtoGameMode : public AWhiteoutGameMode
{
	GENERATED_BODY()

public:
	virtual void InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage) override;

protected:
	virtual AActor* ChoosePlayerStart_Implementation(AController* Player) override;

private:
	UPROPERTY(Transient)
	TArray<TObjectPtr<AActor>> Starts;
};
