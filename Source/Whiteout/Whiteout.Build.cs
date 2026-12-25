using UnrealBuildTool;

public class Whiteout : ModuleRules
{
	public Whiteout(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		// Каждый .cpp собирается отдельно: забытый #include виден сразу, а не после чужой правки.
		bUseUnity = false;
		PublicIncludePaths.Add(ModuleDirectory);

		PublicDependencyModuleNames.AddRange(new string[]
		{
			"Core",
			"CoreUObject",
			"DeveloperSettings",
			"Engine",
			"EnhancedInput",
			"InputCore",
			"NetCore",
			"OnlineSubsystem",
			"PhysicsCore",
			"WhiteoutCore",
		});

		PrivateDependencyModuleNames.AddRange(new string[]
		{
			"Json",
			"OnlineSubsystemUtils",
		});
	}
}
