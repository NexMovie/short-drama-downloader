// Record just the media element, including its own audio, in a fresh browser.
async (video) => {
    if (video.mediaKeys || !video.captureStream) {
        throw new Error("This player does not support recording.");
    }
    // Stop auto-next navigations while the recorder flushes its last frames.
    window.navigation.addEventListener("navigate", event => {
        if (event.cancelable && !event.downloadRequest) event.preventDefault();
    });
    const duration = video.duration;
    if (!Number.isFinite(duration) || duration <= 0 || duration > 480) {
        throw new Error("Expected a short episode of at most eight minutes.");
    }
    video.pause();
    video.loop = false;
    video.playbackRate = 1;
    if (video.currentTime !== 0) {
        await new Promise(resolve => {
            video.addEventListener("seeked", resolve, {once: true});
            video.currentTime = 0;
        });
    }

    // A source change on the player may append tracks for the next episode.
    // Give MediaRecorder a fixed set of tracks from the selected episode.
    const capture = video.captureStream();
    const [audioTrack] = capture.getAudioTracks();
    const [videoTrack] = capture.getVideoTracks();
    if (!audioTrack || !videoTrack) {
        throw new Error("The player must provide audio and video.");
    }
    const stream = new MediaStream([videoTrack, audioTrack]);
    const recorder = new MediaRecorder(stream, {
        mimeType: "video/webm;codecs=vp9,opus",
        videoBitsPerSecond: 5500000,
        audioBitsPerSecond: 160000,
    });
    const chunks = [];
    recorder.ondataavailable = event => chunks.push(event.data);
    const done = new Promise((resolve, reject) => {
        recorder.onstop = resolve;
        recorder.onerror = event => reject(event.error);
    });
    // Keep the player from automatically navigating to the next episode.
    window.addEventListener("ended", event => {
        if (event.target === video) {
            event.stopImmediatePropagation();
            if (recorder.state === "recording") recorder.stop();
        }
    }, {capture: true});
    recorder.start(1000);
    await video.play();
    const timer = setInterval(() => {
        if (video.currentTime >= duration - 0.045 && recorder.state === "recording") {
            video.pause();
            recorder.stop();
        }
    }, 10);
    await done;
    clearInterval(timer);
    if (video.currentTime < duration - 0.15) throw new Error("Playback ended early.");
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob(chunks, {type: "video/webm"}));
    link.download = "episode.webm";
    link.click();
}
