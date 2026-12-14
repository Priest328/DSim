// Copyright Epic Games, Inc. All Rights Reserved.

using System.IO;
using UnrealBuildTool;

public class DSim : ModuleRules
{
	public DSim(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		if (Target.bBuildEditor) PrivateDependencyModuleNames.Add("OutputLog");

		PublicDependencyModuleNames.AddRange(new string[]
		{
			"Core",
			"TraceLog",
			"CoreUObject",
			"Engine",
			"InputCore",
			"EnhancedInput",
			"AIModule",
			"NavigationSystem",
			"Json",
			"JsonUtilities",
			"WebSockets",
			"UMG",
			"StateTreeModule",
			"GameplayStateTreeModule",
		});
	}
}
