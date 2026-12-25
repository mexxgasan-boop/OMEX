#include "World/WhiteoutSurface.h"

#include "Engine/HitResult.h"

const UWhiteoutSurface* UWhiteoutSurface::From(const FHitResult& Hit)
{
	return Cast<UWhiteoutSurface>(Hit.PhysMaterial.Get());
}
