#include "Game/WhiteoutInput.h"

#include "EnhancedActionKeyMapping.h"
#include "InputAction.h"
#include "InputCoreTypes.h"
#include "InputMappingContext.h"
#include "InputModifiers.h"

void UWhiteoutInput::Build()
{
	Context = NewObject<UInputMappingContext>(this, TEXT("Context"));

	MoveForward = AddAction(TEXT("MoveForward"), false);
	MapKey(MoveForward, EKeys::W);
	MapKey(MoveForward, EKeys::S, true);

	MoveRight = AddAction(TEXT("MoveRight"), false);
	MapKey(MoveRight, EKeys::D);
	MapKey(MoveRight, EKeys::A, true);

	LookYaw = AddAction(TEXT("LookYaw"), false);
	MapKey(LookYaw, EKeys::MouseX);

	LookPitch = AddAction(TEXT("LookPitch"), false);
	MapKey(LookPitch, EKeys::MouseY, true);

	Use = AddAction(TEXT("Use"), true);
	MapKey(Use, EKeys::E);
}

UInputAction* UWhiteoutInput::AddAction(const TCHAR* ActionName, bool bIsButton)
{
	UInputAction* Action = NewObject<UInputAction>(this, ActionName);
	Action->ValueType = bIsButton ? EInputActionValueType::Boolean : EInputActionValueType::Axis1D;
	return Action;
}

void UWhiteoutInput::MapKey(const UInputAction* Action, const FKey& Key, bool bNegate)
{
	FEnhancedActionKeyMapping& Mapping = Context->MapKey(Action, Key);
	if (bNegate)
	{
		Mapping.Modifiers.Add(NewObject<UInputModifierNegate>(Context));
	}
}
