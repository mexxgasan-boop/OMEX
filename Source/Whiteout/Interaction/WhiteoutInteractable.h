#pragma once

#include "CoreMinimal.h"
#include "UObject/Interface.h"

#include "WhiteoutInteractable.generated.h"

class AWhiteoutCharacter;

/** Ответ сервера на просьбу игрока. */
UENUM()
enum class EWhiteoutInteractResult : uint8
{
	Done,        // сделано
	HoldStarted, // работа началась: держите кнопку
	AlreadyDone, // кто-то успел раньше, состояние уже другое
	TooFar,
	NotPossible, // сейчас нельзя: нет топлива, нет места у генератора
	TooHeavy,
};

UINTERFACE(MinimalAPI, meta = (CannotImplementInterfaceInBlueprint))
class UWhiteoutInteractable : public UInterface
{
	GENERATED_BODY()
};

/**
 * Объект, с которым можно взаимодействовать.
 *
 * Клиент никогда не меняет объект сам. Он присылает просьбу и номер состояния, которое видел
 * на экране, а сервер выполняет её, только если состояние всё ещё то же. Поэтому двое, нажавшие
 * одновременно, не откроют и тут же не закроют дверь.
 */
class WHITEOUT_API IWhiteoutInteractable
{
	GENERATED_BODY()

public:
	/** Подсказка для игрока. Пусто — сейчас делать нечего. */
	virtual FText GetPrompt(const AWhiteoutCharacter& User) const = 0;

	/** Меняется при каждом изменении объекта, важном для взаимодействия. */
	virtual uint8 GetInteractionState() const = 0;

	/** Точка, до которой должен дотянуться персонаж. */
	virtual FVector GetInteractionPoint() const = 0;

	/** Только сервер. Расстояние и совпадение состояния уже проверены. */
	virtual EWhiteoutInteractResult Interact(AWhiteoutCharacter& User) = 0;

	/** Только сервер. Персонаж отпустил кнопку, отошёл или исчез. */
	virtual void EndHold(AWhiteoutCharacter& User) {}
};
