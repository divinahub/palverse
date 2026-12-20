// Receive only video. The existing owner-authorized control endpoint remains the input channel.
export async function receiveDesktopVideo({post, signal, stun, paint}) {
  const peer = new RTCPeerConnection({iceServers:stun ? [{urls:stun}] : []});
  const video = document.createElement('video');
  video.muted = true;
  video.playsInline = true;
  const close = () => { peer.close(); video.srcObject = null; };
  signal.addEventListener('abort', close, {once:true});
  let last = 0, callback, failed = false, active = true;
  try {
    peer.addTransceiver('video', {direction:'recvonly'});
    peer.ontrack = ({track}) => {
      if (track.kind !== 'video' || !active) return;
      track.onended = () => { failed = true; };
      video.srcObject = new MediaStream([track]);
      video.play().catch(() => { failed = true; });
    };
    await peer.setLocalDescription(await peer.createOffer());
    // Send a single offer including gathered candidates, without a trickle signaling socket.
    const deadline = performance.now()+1500;
    while (!signal.aborted && peer.iceGatheringState !== 'complete' && performance.now()<deadline)
      await new Promise(resolve => setTimeout(resolve,30));
    if (signal.aborted) return;
    const {sdp} = await post('offer',{sdp:peer.localDescription.sdp});
    if (!sdp || signal.aborted) return;
    await peer.setRemoteDescription({type:'answer', sdp});
    const draw = () => {
      if (!active || signal.aborted) return;
      if (video.readyState >= 2 && video.videoWidth) {
        last = performance.now();
        paint(video);
      }
      callback = video.requestVideoFrameCallback(draw);
    };
    draw();
    const start = performance.now();
    let renewal = start;
    while (!signal.aborted && !failed && !['failed','closed'].includes(peer.connectionState)) {
      const now = performance.now();
      if (last ? now-last>2500 : now-start>5000) return;
      if (now >= renewal) {
        await post('keep');
        renewal = now+2000;
      }
      await new Promise(resolve => setTimeout(resolve,150));
    }
  } finally {
    active = false;
    signal.removeEventListener('abort', close);
    if (callback != null) video.cancelVideoFrameCallback(callback);
    close();
  }
}
