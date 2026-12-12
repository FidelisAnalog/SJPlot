import { useState, useCallback, useRef } from 'react';
import { Paper, Typography, Button, Box } from '@mui/material';
import { CloudUpload, FolderOpen, Close } from '@mui/icons-material';

/**
 * Drop area and click-to-browse for one WAV file.
 *   No file yet: a large drop area.
 *   File chosen: the same area, short, showing the file's name and a "Choose file" button.
 * @param {{ title?: string, fileName?: string, note?: string, onFileSelected: (file: File) => void,
 *           onClear?: () => void, disabled?: boolean }} props
 *        note: shown in place of the file name, e.g. while a file loads from a link.
 */
export default function FileInput({ title, fileName, note, onFileSelected, onClear, disabled }) {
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

  const shown = note || fileName;

  return (
    <Paper
      elevation={2}
      onDrop={handleDrop}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onClick={handleClick}
      sx={{
        flex: 1,
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'center',
        alignItems: 'center',
        gap: 1,
        minHeight: shown ? 72 : 160,
        p: 2,
        textAlign: 'center',
        cursor: disabled ? 'default' : 'pointer',
        border: '2px dashed',
        borderColor: dragOver ? 'primary.main' : 'divider',
        bgcolor: dragOver ? 'action.hover' : 'background.paper',
        transition: 'border-color 0.2s, background-color 0.2s',
      }}
    >
      {title && <Typography variant="body2" color="text.secondary" sx={{ fontWeight: 600 }}>{title}</Typography>}
      {shown ? (
        <Box sx={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', justifyContent: 'center', gap: 1.5 }}>
          <Typography sx={{ overflowWrap: 'anywhere' }}>{shown}</Typography>
          {!note && (
            <Button size="small" startIcon={<FolderOpen />} disabled={disabled} sx={{ textTransform: 'none', flexShrink: 0 }}>
              Choose file
            </Button>
          )}
          {!note && onClear && (
            <Button
              size="small" color="error" startIcon={<Close />} disabled={disabled}
              onClick={(e) => { e.stopPropagation(); onClear(); }}
              sx={{ textTransform: 'none', flexShrink: 0 }}
            >
              Clear File
            </Button>
          )}
        </Box>
      ) : (
        <Box>
          <CloudUpload sx={{ fontSize: 40, color: 'text.secondary', mb: 0.5 }} />
          <Typography color="text.secondary">Drop a WAV file here, or click to browse</Typography>
        </Box>
      )}
      <input ref={inputRef} type="file" accept=".wav" style={{ display: 'none' }} onChange={handleFileChange} />
    </Paper>
  );
}
