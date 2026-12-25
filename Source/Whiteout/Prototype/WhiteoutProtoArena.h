#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"

#include "WhiteoutProtoArena.generated.h"

class AWhiteoutDoor;
class AWhiteoutGenerator;
class USceneComponent;
class UStaticMesh;
class UStaticMeshComponent;
class UWhiteoutSurface;

/**
 * Площадка сетевого прототипа: снежное поле, домик с дверью, генератор и канистра.
 * Собрана из стандартных фигур движка, поэтому запускается сразу после сборки C++.
 */
UCLASS()
class WHITEOUT_API AWhiteoutProtoArena : public AActor
{
	GENERATED_BODY()

public:
	AWhiteoutProtoArena();

	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

	/** Где появляется участник с таким порядковым номером, 0-5. */
	static FVector GetStartPoint(int32 Index);

protected:
	virtual void BeginPlay() override;

private:
	UStaticMeshComponent* AddBox(UStaticMesh* Cube, const TCHAR* BoxName, const FVector& Center, const FVector& Size);
	static void Paint(UStaticMeshComponent& Part, const FLinearColor& PartColor);
	void SpawnObjects();

	UFUNCTION()
	void OnRep_Generator();

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<USceneComponent> Base;

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TObjectPtr<UStaticMeshComponent> Snow;

	UPROPERTY(VisibleAnywhere, Category = "WHITEOUT")
	TArray<TObjectPtr<UStaticMeshComponent>> House;

	UPROPERTY()
	TObjectPtr<UWhiteoutSurface> SnowSurface;

	/** По нему каждый клиент включает у себя лампы. */
	UPROPERTY(ReplicatedUsing = OnRep_Generator)
	TObjectPtr<AWhiteoutGenerator> Generator;
};
