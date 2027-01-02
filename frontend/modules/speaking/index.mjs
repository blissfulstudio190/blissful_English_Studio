// OPIc and TOEIC Speaking mock exams: questions, exam screen, report. Loaded when the tab is first opened.
import {createSpeakingExam} from './exam-data.mjs';
import {mountSpeakingSimulation} from './simulation.mjs';

export const mount=studio=>mountSpeakingSimulation(studio,createSpeakingExam());
