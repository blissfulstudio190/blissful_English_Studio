// Feature sources that the page loads as several files, in page order.
import {readFileSync} from 'node:fs';

export const learningToolsSource=()=>['inline-study.js',
 'greenhouse-scene.js',
 'student-garden.js',
 'study-speech.js',
 'learning-progress.js',
 'my-mistakes.js',
 'passage-practice.js',
 'student-materials.js',
 'notebook-capture.js',
 'learning-tools.js',
 'vocabulary-notebook.js',
 'scrap-lesson.js',
 'quiz-editor.js',
 'lesson-builder.js',
 'student-reservations.js']
 .map(name=>readFileSync(new URL('../frontend/js/'+name,import.meta.url),'utf8')).join('');
