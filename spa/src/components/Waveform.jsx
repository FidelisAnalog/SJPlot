import { useEffect, useRef, useState } from 'react';
import { Box, IconButton, Tooltip, Typography } from '@mui/material';
import { ContentCopy, Download } from '@mui/icons-material';
import { parseWav, drawWaveform, waveformCaption, waveformImage } from '../plot/waveform.js';
import { copyImage, downloadBlob } from '../services/clipboard.js';

/** The first file's waveform, for the error view, with its own copy and download. */
export default function Waveform({ bytes }) {
  const left = useRef(null);
  const right = useRef(null);
  const timeline = useRef(null);
  const [audio, setAudio] = useState(null);
  const [problem, setProblem] = useState('');

  useEffect(() => {
    setProblem('');
    try {
      setAudio(parseWav(bytes));
    } catch (e) {
      setAudio(null);
      setProblem(`Unable to display waveform: ${e.message}`);
    }
  }, [bytes]);

  const canvases = () => ({ left: left.current, right: right.current, timeline: timeline.current });

  useEffect(() => {
    if (audio) drawWaveform(audio, canvases());
  }, [audio]);

  if (problem) return <Typography variant="caption" sx={{ display: 'block', mt: 1 }}>{problem}</Typography>;
  if (!audio) return null;

  const canvasSx = { width: '100%', display: 'block', background: '#fff' };
  const download = () => waveformImage(audio, canvases()).then((blob) => {
    const stamp = new Date().toISOString().replace(/[:.]/g, '-').slice(0, -5);
    downloadBlob(blob, `waveform-${audio.sampleRate}Hz-${stamp}.png`);
  });
  const copy = () => copyImage(waveformImage(audio, canvases())).catch((e) => setProblem(e.message));

  return (
    <Box sx={{ position: 'relative', mt: 2, p: 1.5, bgcolor: '#fff', color: '#666', borderRadius: 1 }}>
      <Typography variant="caption" sx={{ display: 'block', mb: 1, color: '#666' }}>
        Audio Waveform ({waveformCaption(audio)})
      </Typography>
      <Box sx={{ position: 'absolute', top: 4, right: 4, display: 'flex' }}>
        <Tooltip title="Copy waveform to clipboard">
          <IconButton size="small" aria-label="Copy waveform to clipboard" onClick={copy} sx={{ color: '#333' }}>
            <ContentCopy fontSize="small" />
          </IconButton>
        </Tooltip>
        <Tooltip title="Download waveform as PNG">
          <IconButton size="small" aria-label="Download waveform as PNG" onClick={download} sx={{ color: '#333' }}>
            <Download fontSize="small" />
          </IconButton>
        </Tooltip>
      </Box>
      <Box component="canvas" ref={left} sx={{ ...canvasSx, height: 100 }} />
      {audio.channels === 2 && <Box component="canvas" ref={right} sx={{ ...canvasSx, height: 100, mt: '2px' }} />}
      <Box component="canvas" ref={timeline} sx={{ ...canvasSx, height: 30, mt: '5px' }} />
    </Box>
  );
}
