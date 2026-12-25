#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"

#include "WhiteoutCharacter.generated.h"

class UCameraComponent;
class USpringArmComponent;
class UStaticMeshComponent;
class UWhiteoutConditionComponent;
class UWhiteoutFeetComponent;
class UWhiteoutInteractionComponent;
struct FInputActionValue;

/** Полярник. */
UCLASS()
class WHITEOUT_API AWhiteoutCharacter : public ACharacter
{
	GENERATED_BODY()

public:
	/** Обычный шаг по плотному снегу: 2,6 м/с. */
	static constexpr float WalkSpeedCms = 260.0f;

	AWhiteoutCharacter(const FObjectInitializer& ObjectInitializer);

	UWhiteoutConditionComponent& GetCondition() const { return *Condition; }
	UWhiteoutInteractionComponent& GetInteraction() const { return *Interaction; }

	/** Постоянный номер участника; 0, пока сервер его не прислал. */
	uint32 GetParticipantId() const;

protected:
	virtual void PostInitializeComponents() override;
	virtual void SetupPlayerInputComponent(UInputComponent* PlayerInputComponent) override;

private:
	void OnMoveForward(const FInputActionValue& Value);
	void OnMoveRight(const FInputActionValue& Value);
	void OnLookYaw(const FInputActionValue& Value);
	void OnLookPitch(const FInputActionValue& Value);
	void OnUsePressed();
	void OnUseReleased();

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<USpringArmComponent> CameraArm;

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<UCameraComponent> Camera;

	/** Виден, только если в проекте нет манекена. */
	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<UStaticMeshComponent> StandIn;

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<UWhiteoutConditionComponent> Condition;

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<UWhiteoutInteractionComponent> Interaction;

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<UWhiteoutFeetComponent> Feet;
};
