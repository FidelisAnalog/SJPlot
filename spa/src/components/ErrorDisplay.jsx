import { useState } from 'react';
import { Box, IconButton, Paper, Tooltip, Typography } from '@mui/material';
import { ContentCopy } from '@mui/icons-material';
import Waveform from './Waveform.jsx';

/**
 * An error message. Under "Show Technical Details": the Python traceback with a copy button,
 * then the first file's waveform.
 * @param {{ message: string, traceback?: string, fileBytes?: Uint8Array }} props
 */
export default function ErrorDisplay({ message, traceback, fileBytes }) {
  const [open, setOpen] = useState(false);

  if (!message) return null;

  return (
    <Paper sx={{ p: 2, bgcolor: 'error.dark', color: 'error.contrastText' }}>
      <Typography variant="body2" sx={{ whiteSpace: 'pre-wrap' }}>❌ {message}</Typography>
      {traceback && (
        <>
          <Typography
            variant="body2"
            sx={{ cursor: 'pointer', fontWeight: 600, textDecoration: 'underline', mt: 1.5, display: 'block' }}
            onClick={() => setOpen(!open)}
          >
            {open ? 'Hide' : 'Show'} Technical Details
          </Typography>
          {open && (
            <>
              <Box sx={{ position: 'relative', mt: 1.5, p: 1.5, bgcolor: '#fff', color: '#333', borderRadius: 1 }}>
                <Tooltip title="Copy to clipboard">
                  <IconButton
                    size="small" aria-label="Copy technical details"
                    onClick={() => navigator.clipboard?.writeText(traceback)}
                    sx={{ position: 'absolute', top: 4, right: 4, color: '#333' }}
                  >
                    <ContentCopy fontSize="small" />
                  </IconButton>
                </Tooltip>
                <Typography component="pre" sx={{ m: 0, whiteSpace: 'pre-wrap', overflow: 'auto', fontSize: '0.75rem', fontFamily: 'monospace' }}>
                  {traceback}
                </Typography>
              </Box>
              {fileBytes && <Waveform bytes={fileBytes} />}
            </>
          )}
        </>
      )}
    </Paper>
  );
}
