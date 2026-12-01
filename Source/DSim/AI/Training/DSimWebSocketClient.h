#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "DSimWebSocketClient.generated.h"

class IWebSocket;
DECLARE_MULTICAST_DELEGATE(FDSimSocketConnected);
DECLARE_MULTICAST_DELEGATE_OneParam(FDSimSocketText, const FString&);
DECLARE_MULTICAST_DELEGATE_OneParam(FDSimSocketFailure, const FString&);
DECLARE_MULTICAST_DELEGATE(FDSimSocketTick);

/** Game-thread-facing WebSocket transport, reusable across episodes. */
UCLASS()
class DSIM_API UDSimWebSocketClient : public UActorComponent
{
	GENERATED_BODY()
public:
	UDSimWebSocketClient();
	void Connect(const FString& Url);
	bool SendText(const FString& Text);
	bool IsConnected() const;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;
	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;
	FDSimSocketConnected OnConnected;
	FDSimSocketText OnText;
	FDSimSocketFailure OnFailure;
	FDSimSocketTick OnTick;
private:
	void DispatchConnected();
	void DispatchText(const FString& Text);
	void DispatchFailure(const FString& Reason);
	TSharedPtr<IWebSocket> Socket;
	FString CurrentUrl;
	bool bClosing = false;
	uint32 ConnectionGeneration = 0;
};
