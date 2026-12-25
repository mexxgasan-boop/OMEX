using UnrealBuildTool;

// Игровая логика на чистом C++: погода, тепло, предметы, совместная работа, следы.
// Не использует типы движка, поэтому тот же код проверяют автотесты Tests/Core без Unreal Engine.
public class WhiteoutCore : ModuleRules
{
	public WhiteoutCore(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.NoPCHs;
		bUseUnity = false;
		PublicDependencyModuleNames.Add("Core");
	}
}
