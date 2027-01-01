import { useEffect, useRef } from 'react';
import { useCamera } from '../hooks/useCamera';

export default function CameraDialog({ onCapture, onClose }) {
  const dialogRef = useRef(null);
  const videoRef = useRef(null);
  const { stream, error, startCamera, capturePhoto, stopCamera } = useCamera();

  useEffect(() => {
    dialogRef.current.showModal();
    startCamera().catch(() => {}); // the hook reports the error
    return stopCamera;
  }, [startCamera, stopCamera]);

  useEffect(() => {
    if (videoRef.current) videoRef.current.srcObject = stream;
  }, [stream]);

  const takePhoto = () => {
    const photo = capturePhoto(videoRef);
    if (photo) onCapture(photo);
  };

  return (
    <dialog ref={dialogRef} className="camera" onClose={onClose} aria-label="Camera">
      {error ? (
        <p className="error">{error}</p>
      ) : (
        <video ref={videoRef} autoPlay playsInline muted />
      )}
      <div className="camera__actions">
        <button type="button" className="button" onClick={onClose}>Cancel</button>
        <button
          type="button"
          className="button button--solid"
          onClick={takePhoto}
          disabled={!stream}
        >
          Take photo
        </button>
      </div>
    </dialog>
  );
}
