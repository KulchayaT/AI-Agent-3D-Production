using UnrealBuildTool;
public class A3PS : ModuleRules {
 public A3PS(ReadOnlyTargetRules Target) : base(Target){
  PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
  PublicDependencyModuleNames.AddRange(new[]{"Core","CoreUObject","Engine","InputCore","Json","HTTP","Slate","SlateCore","UMG"});
 }
}
