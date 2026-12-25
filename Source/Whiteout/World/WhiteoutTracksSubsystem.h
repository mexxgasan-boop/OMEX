#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "WhiteoutCore/SnowTracks.h"

#include "WhiteoutTracksSubsystem.generated.h"

class UMaterialInstanceDynamic;
class UPrimitiveComponent;
class UTexture2D;
class UTextureRenderTarget2D;

/**
 * Следы на снегу вокруг камеры. Каждый компьютер рисует их сам по ногам персонажей,
 * которых видит; по сети не передаётся ничего.
 *
 * Карта следов — квадрат, который едет за камерой: чем светлее точка, тем глубже вдавлен снег.
 * Материал снега получает её через параметры TracksMap и TracksWindow (X, Y центра и сторона, см).
 */
UCLASS()
class WHITEOUT_API UWhiteoutTracksSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	/** Этим тегом на карте помечены акторы со снегом, на котором остаются следы. */
	static const FName GroundTag;

	/** Такая глубина закрашивает карту следов полностью. То же число записано в материале снега. */
	static constexpr float FullDepthCm = 20.0f;

	virtual void OnWorldBeginPlay(UWorld& InWorld) override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;

	void AddTrack(const FVector& Place, float YawDeg, float DepthCm, bool bLeft);

	/** Подключает снежную поверхность, которой не было на карте с начала игры. */
	void AddGround(UPrimitiveComponent& Ground);

protected:
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual bool DoesSupportWorldType(const EWorldType::Type WorldType) const override;

private:
	bool FollowViewer();
	void Redraw();

	Whiteout::FSnowTracks Tracks{ 600 };
	FVector2D WindowCenter = FVector2D::ZeroVector;
	bool bWindowPlaced = false;

	UPROPERTY(Transient)
	TObjectPtr<UTexture2D> Footprint;

	UPROPERTY(Transient)
	TObjectPtr<UTextureRenderTarget2D> Map;

	UPROPERTY(Transient)
	TArray<TObjectPtr<UMaterialInstanceDynamic>> Grounds;
};
