import { useState, useCallback, useRef } from 'react';
import { Paper, Typography, Button, Box } from '@mui/material';
import { CloudUpload, FolderOpen } from '@mui/icons-material';

/**
 * Drop area and click-to-browse for one WAV file.
 *   No file yet: a large drop area.
 *   File chosen: the same area, short, showing the file's name and a "Choose file" button.
 */
export default function FileInput({ fileName, onFileSelected, disabled }) {
  const [dragOver, setDragOver] = useState(false);
  const inputRef = useRef(null);

  const handleDrop = useCallback((e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragOver(false);
    const file = e.dataTransfer.files[0];
    if (file && !disabled) onFileSelected(file);
  }, [onFileSelected, disabled]);

  const handleDragOver = useCallback((e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragOver(true);
  }, []);

  const handleDragLeave = useCallback((e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragOver(false);
  }, []);

  const handleClick = useCallback(() => {
    if (!disabled) inputRef.current?.click();
  }, [disabled]);

  const handleFileChange = useCallback((e) => {
    const file = e.target.files?.[0];
    if (file) onFileSelected(file);
    e.target.value = '';
  }, [onFileSelected]);

  return (
    <Paper
      elevation={2}
      onDrop={handleDrop}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onClick={handleClick}
      sx={{
        display: 'flex',
        flexDirection: fileName ? 'row' : 'column',
        justifyContent: 'center',
        alignItems: 'center',
        gap: fileName ? 2 : 0,
        minHeight: fileName ? 72 : 180,
        p: 2,
        textAlign: 'center',
        cursor: disabled ? 'default' : 'pointer',
        border: '2px dashed',
        borderColor: dragOver ? 'primary.main' : 'divider',
        bgcolor: dragOver ? 'action.hover' : 'background.paper',
        transition: 'border-color 0.2s, background-color 0.2s',
      }}
    >
      {fileName ? (
        <>
          <Typography sx={{ overflowWrap: 'anywhere' }}>{fileName}</Typography>
          <Button size="small" startIcon={<FolderOpen />} disabled={disabled} sx={{ textTransform: 'none', flexShrink: 0 }}>
            Choose file
          </Button>
        </>
      ) : (
        <Box>
          <CloudUpload sx={{ fontSize: 48, color: 'text.secondary', mb: 1 }} />
          <Typography color="text.secondary">Drop a WAV file here, or click to browse</Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5, fontSize: '0.8rem' }}>
            A recording of the test record's sweep bands
          </Typography>
        </Box>
      )}
      <input ref={inputRef} type="file" accept=".wav" style={{ display: 'none' }} onChange={handleFileChange} />
    </Paper>
  );
}
