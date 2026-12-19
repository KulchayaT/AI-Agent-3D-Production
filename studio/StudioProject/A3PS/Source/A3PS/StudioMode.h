#pragma once
#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/HUD.h"
#include "Fonts/SlateFontInfo.h"
#include "StudioMode.generated.h"

UCLASS()
class A3PS_API AStudioMode : public AGameModeBase {
 GENERATED_BODY()
public:
 AStudioMode();
};
struct FDesk {
 FVector P; float Yaw; FString Name,Task,Path;
 class UPoseableMeshComponent* Body=nullptr;
 float Scale=1,Offset=0,Base=0,Face=0,Height=155;
 FVector Front,Side;
 TArray<FTransform> Rest;
};
struct FTaskRow { FString Id,Title,Stage,State; int32 Agent=0,Percent=0,Pos=0,Seconds=0; };
struct FStepRow { FString Id,Status,Note; int32 Agent=0,Seconds=0; };
struct FTalk { FString Text,Step; int32 From=0,To=0; };
struct FMetric { FString Name,Op; double Value=0,Limit=0; bool Ok=true; };
struct FHit { float X,Y,W,H; FString Act,Arg; };
UCLASS()
class A3PS_API AStudioHUD : public AHUD {
 GENERATED_BODY()
public:
 virtual void BeginPlay() override;
 virtual void DrawHUD() override;
 virtual void Tick(float D) override;
 AStudioHUD();
 void Scene();
 void Pose(int32 i,float dt);
 void Pull();
 void Crew();
 void Command(const FString& Act,const FString& Arg=FString());
 FSlateFontInfo Face(float Px,bool Bold=false)const;
 float Wide(const FString& S,float Px,bool Bold=false)const;
 void Say(const FString& S,float X,float Y,FLinearColor C,float Px,bool Bold=false,int32 Align=0);
 const TArray<FString>& Wrap(const FString& S,float Width,float Px,bool Bold=false);
 FString Fit(const FString& S,float Width,float Px,bool Bold=false);
 void Box(float X,float Y,float W,float H,FLinearColor C);
 bool Hover(float X,float Y,float W,float H)const;
 void Button(const FString& T,float X,float Y,float W,float H,const FString& Act,const FString& Arg,bool On,bool Main=false);
 TArray<FDesk> People;
 TMap<FString,class UInstancedStaticMeshComponent*> Parts;
 AActor* Room=nullptr;
 class ACameraActor* Camera=nullptr;
 float Clock=0,LastPoll=-5,LastOK=-10,NextMove=0,Gait=0,Heading=180;
 int32 Active=0,Inspect=-1,Stop=1,Count=0,Offset=0,First=0,Tab=0,Online=0,Working=0,Queue=0,Score=0,Attempt=0;
 bool Pending=false,Auto=true,Shot=false,Clicked=false,Panel=true,CanRepair=false,CanWaive=false,CanResume=false,CanPause=false,CanTest=false,OfficeView=false,Modular=false;
 TArray<FTransform> SeatAnchors;
 FVector Boss=FVector(-150,0,0),Goal=Boss;
 float UI=1,Canvas_W=0,Zoom=1,NoticeAt=-10;
 FString Base,Job,Shown,Why,Verdict,Notice;
 FTaskRow Sel;
 TSharedPtr<class SStudioPaint> Paint;
 TArray<FTaskRow> Tasks;
 TArray<FStepRow> Steps;
 TArray<FTalk> Log;
 TArray<FMetric> Metrics;
 TArray<FString> Doing[8];
 int32 Waits[8]={};
 TArray<FHit> Hits;
 TMap<FString,TArray<FString>> Wraps;
 TArray<FVector2D> Screen;
 FVector2D Mouse=FVector2D(-1,-1);
};

