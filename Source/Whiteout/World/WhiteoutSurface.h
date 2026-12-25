#pragma once

#include "CoreMinimal.h"
#include "PhysicalMaterials/PhysicalMaterial.h"

#include "WhiteoutSurface.generated.h"

struct FHitResult;

UENUM(BlueprintType)
enum class EWhiteoutSurfaceKind : uint8
{
	Snow,
	PackedSnow,
	Ice,
	Metal,
	Wood,
	Rock,
};

/**
 * Физический материал, который знает, что это за поверхность. Обычный список поверхностей
 * Unreal хранится в настройках проекта, а плагин их не меняет, поэтому вид задан прямо здесь.
 */
UCLASS(BlueprintType)
class WHITEOUT_API UWhiteoutSurface : public UPhysicalMaterial
{
	GENERATED_BODY()

public:
	/** Поверхность, в которую попал луч, или nullptr, если она обычная. */
	static const UWhiteoutSurface* From(const FHitResult& Hit);

	bool IsSnow() const { return Kind == EWhiteoutSurfaceKind::Snow || Kind == EWhiteoutSurfaceKind::PackedSnow; }

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "WHITEOUT")
	EWhiteoutSurfaceKind Kind = EWhiteoutSurfaceKind::Snow;

	/** Насколько глубоко проваливается нога, см. Ноль — следов не остаётся. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "WHITEOUT", meta = (ClampMin = 0, ClampMax = 40))
	float TrackDepthCm = 0.0f;
};
