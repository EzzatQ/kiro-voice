# What must keep working

Every fix and feature the owner asked for, one entry each, with the tests that prove it. How to run and extend this list
is in [README.md](README.md). `tests/test_evals.py` fails when an entry names a test that no longer exists.

- A line in code marks is an automated check.
- **Real voice** is a conversation with a real voice model, in `tools/voice_cases.py`. It costs money, so it runs by hand.
- **Live** is a step for a person, because no test can prove it: it needs a real call, a real Kiro Crew or a real phone.
- **Broken now** says what does not work yet. An automated check for it is marked as a known failure; what only a real voice shows has no such mark.

## Sessions and tasks

### session-status
Asked how the sessions stand, the voice can tell it for every session, also those it did not start.

- `test_orchestrator.BotChatTests.test_list_open_says_how_every_session_stands`
- `test_orchestrator.BotChatTests.test_nothing_is_said_about_waiting_when_nothing_waits`
- `test_orchestrator.BotChatTests.test_read_session_full_reply_preview_and_unclear_names`
- `test_live.SessionRowTests.test_the_full_reply_is_used_only_when_it_is_the_current_one`
- `test_voice_rules.CallPageRules.test_every_session_is_in_reach`
- `test_voice_rules.CallPageRules.test_how_things_stand_is_looked_up_every_time`
- Real voice: `does-anything-need-me`
- Real voice: `how-are-my-sessions`
- Real voice: `one-session`

### session-write
The voice can write into a session the owner started, found by a part of its name. When two names fit, it asks.

- `test_orchestrator.BotChatTests.test_a_message_to_a_session_by_name_without_being_connected`
- `test_orchestrator.BotChatTests.test_a_session_is_found_the_way_people_say_it`
- `test_orchestrator.BotChatTests.test_two_sessions_that_match_are_asked_about_and_nothing_is_sent`
- `test_orchestrator.BotChatTests.test_a_refused_message_to_a_session_leaves_no_task`
- Real voice: `write-into-my-session`

### put-through
"Put me through to ..." connects the owner to a session or a Bot, and "back" ends it. One call carries all of it.

- `test_orchestrator.BotChatTests.test_connected_to_a_session_the_app_did_not_start`
- `test_orchestrator.BotTests.test_put_through_and_back`
- `test_orchestrator.FromThePageTests.test_the_owner_changes_who_is_on_the_line_and_back`
- `test_whole_call.WholeCallTests.test_the_owner_moves_a_running_call_and_the_voice_is_told`
- `ui/call.shot.mjs: one on the line`
- Real voice: `put-me-through`
- Real voice: `more-while-put-through`
- Real voice: `the-same-bot-again`
- Live (call): say "Put me through to", a name, one sentence, then "Back". Do it five times, with the same name: it once worked twice and then failed three times. The likely cause is repaired, see `back-once`.

### speaks-as-the-one-on-the-line
Put through to a session or a Bot, the voice is that session or Bot: it speaks in the first person, knows its latest message and has only the tools that belong there. Other news waits until the owner asks. Back in Kiro Voice, the voice knows what was said there. The same holds for Talk on a session. Each has a conversation of its own with the voice service, which goes on when the owner comes again in the same call.

- `test_line.Persona.test_the_voice_is_the_one_on_the_line`
- `test_line.Persona.test_its_news_is_its_own_and_other_news_is_not`
- `test_line.Persona.test_going_back_is_no_work_for_it`
- `test_line.Persona.test_its_tools_need_no_name`
- `test_line.Calls.test_a_conversation_of_its_own_and_back`
- `test_voice_rules.TalkRules.test_it_speaks_as_the_session`
- Real voice: `talk-updates`
- Real voice: `confirm-on-the-line`
- `test_line.Calls.test_other_news_waits_while_somebody_is_on_the_line`
- `test_line.Calls.test_a_result_for_the_voice_before_is_not_lost`
- `test_line.Calls.test_after_a_drop_the_same_one_is_on_the_line`
- `test_nova.NovaTests.test_each_conversation_keeps_its_own_history`
- `test_gemini.Gemini.test_a_conversation_is_found_again_by_its_handle`
- `test_grok.Grok.test_a_conversation_is_found_again_by_its_id`
- Real voice: `speak-as-the-bot`
- Real voice: `others-wait-while-on-the-line`
- Real voice: `put-me-through`

### back-once
"Back to Kiro Voice", also when it is misheard, leads back once. The same words never put the owner through to somebody again, and the voice says that it is back and does not look for a session of that name. On the next visit to the same session or Bot the old "back" does not count: the owner stays there until they ask again.

- `test_line.Persona.test_the_words_that_led_back_are_not_done_again`
- `test_line.Persona.test_on_a_second_visit_an_old_goodbye_does_not_lead_away`
- `test_line.Calls.test_a_conversation_of_its_own_and_back`
- `test_nova.NovaTests.test_a_goodbye_is_not_carried_over_to_the_next_visit`
- Real voice: `the-same-bot-again`
- Real voice: `news-after-coming-back`
- Real voice: `back-and-on`

### no-made-up-opinion
Asked on the line what it would choose, what it recommends or why it did something, the voice tells only what that session or Bot wrote. If that is not there, the question goes to it, as a question about its opinion and not the owner's. The voice never makes up a choice or a reason.

- `test_line.Persona.test_an_opinion_is_asked_for_not_made_up`
- Real voice: `asked-for-an-opinion`

### quiet-while-put-through
Put through to a session or Bot, nothing about the others comes by itself: no update, question or approval by voice, no "Next" and no "good moment to move on", nothing that opens or pops up on the page. This also holds after the owner asked what else is new, and for a question that was put before. The page only counts what waits, on "Back to Kiro Voice" and on the minimized control. Back in Kiro Voice, the voice says that it is back and then tells what waited, without another rest.

- `test_line.Calls.test_other_news_waits_while_somebody_is_on_the_line`
- `test_line.Calls.test_after_next_the_one_on_the_line_stays_the_subject`
- `test_line.Calls.test_a_question_from_before_is_not_put_to_the_one_on_the_line`
- `test_line.Calls.test_what_the_owner_does_on_the_screen_about_others_is_for_kiro_voice`
- `reduce.test.mjs: the topic, what waits, and the moment to move on`
- `ui/call.shot.mjs: elsewhere computer`
- `ui/call.shot.mjs: elsewhere phone`
- `ui/call.shot.mjs: elsewhere low`
- Real voice: `news-after-coming-back`

### a-voice-for-each
Each Bot and session speaks with a voice of its own when the owner is put through to it, with every voice service. Without a choice they differ from each other and from Kiro Voice as far as the service has voices for the owner's languages, and stay the same from call to call. In Settings the owner picks others or turns it off.

- `test_voices.Picking.test_everybody_sounds_different`
- `test_voices.Picking.test_a_session_does_not_sound_like_a_bot_while_there_are_others`
- `test_voices.Picking.test_it_stays_from_call_to_call`
- `test_voices.Picking.test_the_owners_choice_wins_and_nobody_else_gets_it`
- `test_voices.Picking.test_a_voice_that_speaks_the_language`
- `test_voices.OnTheLine.test_the_voice_changes_with_the_line_and_back`
- `test_voices.ForSettings.test_the_list`
- `test_voices.ForSettings.test_what_can_be_saved`
- `settings.test.mjs: each Bot and session can get a voice of its own`
- Real voice: `each-in-its-voice`

### kiro-voice-folder
A session that a call starts is filed in one "Kiro Voice" folder. A folder that fails never stops the task.

- `test_orchestrator.FolderTests.test_a_started_session_goes_into_the_kiro_voice_folder`
- `test_orchestrator.FolderTests.test_a_folder_that_fails_does_not_stop_the_task`
- `test_crew.Sessions.test_two_calls_make_one_folder`

### follow-up-from-memory
A follow-up question is answered from what the session already said. Only when the answer is not there, or the owner asks for it, does the session get the question.

- `test_voice_rules.CallPageRules.test_follow_ups_are_answered_from_what_is_known`
- `test_voice_rules.TalkRules.test_follow_ups_are_answered_from_what_is_known`
- `test_voice_rules.LongAnswers.test_the_voice_gets_the_whole_of_a_long_answer`
- Real voice: `follow-up`
- Real voice: `talk-updates`

### one-session-knows-its-work
A session on the line knows that it has only its latest message at hand. Asked for its status when it has only the start of that message, or about all of its work, it looks in its own chat. It does not offer to "ask the session", and does not pass its latest message off as everything.

- `test_line.Persona.test_with_only_the_start_of_its_message_it_asks_itself`
- `test_talk_tools.Finding.test_only_the_start_of_a_reply`
- `test_talk_tools.Finding.test_the_latest_message_is_not_all_of_the_work`
- `test_talk_tools.Finding.test_another_session_is_not_spoken_for`
- `test_voice_rules.TalkRules.test_the_latest_message_is_not_all_of_the_work`
- Real voice: `only-the-start-on-the-line`
- Real voice: `all-of-its-papers`

### says-it-once
What the voice said before a tool answered is not said again after it, and no answer is begun twice.

- `test_whole_call.WholeCallTests.test_what_the_voice_said_before_a_tool_answered_is_not_said_again`
- `test_whole_call.WholeCallTests.test_a_card_is_not_announced_twice_when_the_words_come_late`
- `test_whole_call.WholeCallTests.test_a_card_does_not_wait_long_in_silence_nor_for_ever`
- `test_voice_evals.MoreTests.test_an_answer_that_begins_again_is_found`
- Real voice: `show-me-the-command`

### only-the-start
An answer reaches the voice in full, also when it has a numbered list near its start. If only the short start of it can be read, the voice says so once and does not guess the rest.

- `test_live.FeedTests.test_a_preview_matches_its_message_despite_markdown`
- `test_orchestrator.BotChatTests.test_a_cut_off_answer_is_told_as_one_and_nobody_guesses_the_rest`
- Real voice: `only-the-start`
- Real voice: `a-list-in-a-bots-answer`

### more-while-an-approval-waits
More work for a task that waits for an approval is sent on, or the owner hears plainly that it was not sent.

- `test_voice_rules.SaysWhatIsTrue.test_a_spoken_yes_does_not_reach_a_task_that_waits_for_approval`
- `test_voice_rules.SaysWhatIsTrue.test_an_approval_that_the_owner_knows_is_not_announced_again_after_more_work`
- Real voice: `more-while-an-approval-waits`

### the-right-one-on-the-line
A session whose name ends with the name of a Bot is not mistaken for that Bot. If nothing fits, the voice asks.

- `test_orchestrator.BotChatTests.test_a_session_whose_title_ends_with_a_bots_name_is_not_the_bot`
- Real voice: `a-session-named-after-a-bot`

### tell-me-more
"Tell me more" brings what was not said yet, never the same summary again, up to the end of a long answer. The owner can also ask about one point, or for the whole text word for word. The app remembers how far the voice has read. It says that something is not in an answer only after it has read all of it, and "that was all" only after it has told all of it. None of this goes to the session.

- `test_reading.Parts.test_nothing_is_lost_and_no_part_is_too_long`
- `test_reading.Notes.test_the_app_knows_where_the_voice_stopped`
- `test_reading.Notes.test_what_the_voice_is_told_about_each_part`
- `test_voice_rules.LongAnswers.test_nothing_is_called_missing_before_the_last_part`
- `test_voice_rules.LongAnswers.test_read_is_not_told`
- `test_orchestrator.BotChatTests.test_more_of_a_bots_answer_after_the_stream_was_away`
- `test_voice_evals.MoreTests.test_new_points_pass_and_the_same_summary_does_not`
- Real voice: `tell-me-more`
- Real voice: `talk-more`
- Real voice: `more-while-put-through`
- Real voice: `more-about-one-point`
- Real voice: `far-into-a-long-answer`
- Real voice: `not-in-a-long-answer`
- Real voice: `word-for-word`
- Real voice: `word-for-word-in-pieces`

### subject-change-is-named
When the voice moves to another subject it says so and names it. With several answers it says how many there are.

- `test_voice_rules.CallPageRules.test_a_new_subject_is_named_first`
- `test_orchestrator.AlwaysOnTests.test_news_names_its_subject`
- Real voice: `two-subjects`
- Real voice: `waits-for-next`

### late-results
"A worker is on it" is not the end. The real result that comes later is told too, in this call or in the next one.

- `test_orchestrator.TaskTests.test_the_result_that_comes_after_a_worker_reports_is_told_too`
- `test_orchestrator.TaskTests.test_following_ends_when_the_owner_takes_over_or_after_hours`
- `test_orchestrator.TaskTests.test_a_result_after_the_call_is_told_in_the_next_one`
- `test_orchestrator.BotChatTests.test_a_later_answer_in_the_owners_chat_is_told_and_their_own_talk_is_not`
- Real voice: `new-task`

### stop-holds
A stopped task stays stopped: waiting messages are taken out first, and a session that wakes up is stopped again. Until it rests, the voice does not call it stopped.

- `test_orchestrator.TaskTests.test_stop`
- `test_orchestrator.TaskTests.test_a_stop_that_has_not_taken_yet_is_not_called_stopped`
- `test_orchestrator.TaskTests.test_a_stopped_session_that_wakes_up_is_stopped_again`
- `test_orchestrator.CrewWireTests.test_a_stop_first_takes_the_waiting_messages_out`
- Real voice: `stop-it`

### queued-messages
A message to a session or Bot that is still busy waits. The owner can hear what waits, take one back or have all made into one, by voice, also while put through. A cancelled message never runs. When it is not clear which one is meant, nothing is cancelled. A waiting message is never lost without a word: it outlives the call and a restart, and if it cannot go out the owner is told.

- `test_queued.ForABot.test_a_message_to_a_busy_bot_waits_and_then_goes_out_in_turn`
- `test_queued.ForABot.test_the_last_one_is_cancelled_and_never_goes_out`
- `test_queued.ForABot.test_all_are_cancelled_and_the_running_answer_is_still_told`
- `test_queued.ForABot.test_merged_messages_go_out_as_one`
- `test_queued.ForABot.test_an_unclear_wish_cancels_nothing`
- `test_queued.ForABot.test_while_put_through_no_name_is_needed_and_a_wrong_one_hits_nobody`
- `test_queued.ForABot.test_a_question_is_answered_before_what_waits`
- `test_queued.ForABot.test_hanging_up_changes_nothing`
- `test_queued.ForABot.test_a_restart_keeps_them_also_between_an_answer_and_the_next_message`
- `test_queued.ForABot.test_what_can_not_go_out_is_told`
- `test_queued.ForABot.test_a_refusal_and_a_closed_chat_are_told`
- `test_queued.ForABot.test_stopping_drops_them_and_says_so`
- `test_queued.ForAChatTheOwnerUses.test_what_runs_there_is_not_taken_for_the_answer`
- `test_queued.ForAChatTheOwnerUses.test_a_cancelled_only_message_leaves_no_open_task`
- `test_queued.ForASessionOfThisApp.test_cancel_in_kiro_crews_own_queue`
- `test_queued.ForASessionOfThisApp.test_merge_there`
- `test_queued.ForASessionOfThisApp.test_too_late_changes_nothing_and_is_said`
- Real voice: `cancel-the-last-queued`
- Real voice: `merge-the-queued`
- Real voice: `what-is-queued`
- Real voice: `take-it-back-from-a-bot`
- Live (Kiro Crew): send a busy Bot two messages by voice, cancel the last one, and see in its chat that only the first one arrives.

### sent-means-sent
The voice says "sent" or "started" only after it happened. A claim without a send is caught and put right, in every language people call in.

- `test_voice_rules.CallPageRules.test_the_tool_comes_before_the_words`
- `test_voice_rules.CallPageRules.test_a_remark_is_no_work`
- `test_voice_rules.SaysWhatIsTrue.test_a_message_that_reached_nobody_is_marked_as_not_sent`
- `test_whole_call.WholeCallTests.test_a_claim_that_something_was_sent_is_checked`
- `test_whole_call.ClaimTests.test_what_counts_as_a_claim`
- `test_whole_call.ClaimTests.test_claims_in_other_languages`
- `test_call_reminders.Claims.test_claimed_but_not_sent`
- `test_call_reminders.Claims.test_really_sent`
- Real voice: `new-task`
- Real voice: `not-sent`

### spoken-answer-arrives
An answer given out loud reaches the session that asked, in any language, and its card goes away once it is sent.

- `test_whole_call.WholeCallTests.test_an_answer_spoken_in_arabic_reaches_the_session_and_the_card_goes`
- `test_call_reminders.Questions.test_answered_but_not_sent`
- `test_call_reminders.Questions.test_the_voice_asks_back`
- Real voice: `answer-a-question`
- Real voice: `answer-in-spanish`

### one-task-per-subject
A second request on a subject goes to the task that is already open. A new one starts only for a new subject, or when the owner asks for it.

- `test_orchestrator.SameSubjectTests.test_a_second_task_on_a_subject_is_not_started_by_itself`
- `test_orchestrator.SameSubjectTests.test_other_subjects_and_tasks_of_no_use_are_no_hindrance`
- Real voice: `same-subject`

### real-reason-for-a-failure
When something fails, the voice gives the real reason and what the owner can do.

- `test_orchestrator.BotWithAChatTests.test_without_a_chat_the_owner_hears_what_to_do_and_then_it_works`
- `test_live.SessionRowTests.test_a_closed_bot_chat_says_what_the_owner_must_do`
- `test_orchestrator.TaskTests.test_failures_are_told`
- Real voice: `not-sent`

### kiro-crew-away
While Kiro Crew is offline no task is marked failed. When it is back, tasks are checked again and answers are told. Tasks an outage had marked wrongly are put right.

- `test_orchestrator.KiroCrewAwayTests.test_a_long_outage_fails_no_task_and_the_answer_is_told_afterwards`
- `test_orchestrator.KiroCrewAwayTests.test_a_session_gets_time_to_wake_up_after_an_outage`
- `test_orchestrator.KiroCrewAwayTests.test_a_task_an_outage_marked_failed_is_checked_again`
- `test_orchestrator.KiroCrewAwayTests.test_a_task_that_answered_before_never_ends_as_never_answered`
- `test_orchestrator.KiroCrewAwayTests.test_other_errors_still_fail_a_task`
- Live (Kiro Crew): restart Kiro Crew while a task works. The task goes on afterwards.

### news-is-quick
A finished session is noticed within 2.5 seconds. News on the subject you are on is told at the next pause; news on another one waits, see `one-subject-at-a-time`. News the voice does not take up is given once more, and news that arrives while the connection is renewed is not lost.

- `test_session_watch.Following.test_sleeps_first_and_counts`
- `test_call_news.Telling.test_told_when_it_was_played_to_its_end`
- `test_call_news.OtherSubjects.test_the_same_subject_comes_at_the_next_pause`
- `test_call_news.Telling.test_not_taken_up_is_given_once_more`
- `test_call_news.Telling.test_captions_do_not_make_an_answer`
- `test_nova.NovaTests.test_an_answer_becomes_events_and_a_preview_is_not_a_caption`
- `test_nova.NovaTests.test_news_during_a_renewal_goes_to_the_next_connection`
- Real voice: `same-subject-comes-at-once`

### one-subject-at-a-time
Nothing barges in. News on another subject waits until you say "next", ask what is new, go to that subject, or rest for 8 seconds (20 after a question of the voice). Then the voice says how many updates wait and names the subject first. Questions come before results.

- `test_call_news.OtherSubjects.test_waits_for_a_rest`
- `test_whole_call.WholeCallTests.test_the_subject_ends_when_the_owner_goes_back_or_asks_about_all`
- `test_orchestrator.BotWithAChatTests.test_what_the_owner_says_is_no_title`
- `test_call_news.OtherSubjects.test_never_while_the_owner_goes_on_talking`
- `test_call_news.OtherSubjects.test_a_long_speech_without_a_transcript_is_no_rest`
- `test_call_news.OtherSubjects.test_a_noisy_street_does_not_hold_it_back_for_ever`
- `test_call_news.OtherSubjects.test_a_tool_that_runs_is_no_rest`
- `test_call_news.OtherSubjects.test_a_rest_is_longer_after_a_question`
- `test_call_news.OtherSubjects.test_going_to_a_subject_brings_its_news`
- `test_call_news.OtherSubjects.test_next_by_voice`
- `test_call_news.OtherSubjects.test_next_by_name`
- `test_call_news.OtherSubjects.test_next_on_the_page`
- `test_call_news.OtherSubjects.test_all_that_is_new_there_is_told_at_once`
- `test_call_news.Page.test_the_phases`
- `test_call_news.Page.test_one_sound_at_the_next_pause`
- `test_voice_rules.CallPageRules.test_one_subject_at_a_time`
- Real voice: `waits-for-next`
- Real voice: `tells-after-a-rest`
- Real voice: `whats-new`
- Real voice: `same-subject-comes-at-once`
- Real voice: `time-to-think`
- Live (call): let a second session finish while you talk about the first. Are 8 seconds of rest right for you, and 20 after a question?

### your-turn
After a question, or when the voice asks the owner to go on, it is the owner's turn: more news on the same subject waits 10 seconds, other news 20. While an answer to the owner is due, nothing is told and the page does not offer to move on.

- `test_call_news.OtherSubjects.test_a_question_counts_before_its_caption_comes`
- `test_call_news.OtherSubjects.test_nobody_moves_on_while_the_owner_waits_for_an_answer`
- `test_call_news.OtherSubjects.test_more_on_the_same_subject_leaves_the_owner_their_turn`
- `test_call_news.OtherSubjects.test_no_news_between_the_plan_of_an_answer_and_its_sound`
- `test_updates.Records.test_an_answer_to_a_question_is_not_for_the_news_after_it`
- Real voice: `my-turn-first`

### words-before-their-caption
A service that knows its words before they are heard passes them to the page, which can show them while the voice speaks. They never join the conversation.

- `test_call_news.OtherSubjects.test_the_page_can_show_what_is_about_to_be_said`

### stay-on-this
"Stay on this" keeps other updates waiting until you say "next" or go elsewhere. It also works when the voice has just begun on the next subject: that update waits again.

- `test_call_news.Stay.test_stops_the_clock_until_next`
- `test_call_news.Stay.test_from_the_page_and_ended_by_a_move`
- `test_call_news.Stay.test_right_after_the_next_subject_was_named`
- `test_call_news.Stay.test_later_it_means_the_new_subject`
- `test_voice_rules.CallPageRules.test_one_subject_at_a_time`
- Real voice: `stay-on-this`
- Real voice: `stay-after-it-was-named`

### heard-once
What you heard is not told again, in this call or the next one, also when you read it on the page or answered it in the dashboard. An update that was cut off is told once more, after the voice answered you. After that it stands as not confirmed. When you let the voice go on and it tells the rest, that counts as told.

- `test_call_news.TheRest.test_the_rest_is_not_told_again`
- `test_call_news.TheRest.test_nor_when_the_owner_answers_at_once`
- `test_call_news.TheRest.test_another_answer_is_not_the_rest`
- `test_call_news.TheRest.test_a_late_caption_of_what_was_cut_off_is_not_the_rest`
- `test_call_news.TheRest.test_the_rest_cut_off_as_well_is_told_once_more`
- `test_call_news.TheRest.test_something_newer_there_is_still_told`
- `test_call_news.Telling.test_cut_off_is_told_once_more_after_the_owner_was_answered`
- `test_call_news.Telling.test_a_turn_that_answers_the_owner_does_not_count`
- `test_call_news.Telling.test_an_answer_over_the_last_word_is_no_interruption`
- `test_call_news.Telling.test_a_very_short_turn_does_not_count_unless_it_names_the_news`
- `test_call_news.OtherSubjects.test_an_answer_the_voice_reads_out_is_not_told_again`
- `test_updates.Records.test_told_twice_without_a_sign_is_not_confirmed`
- `test_updates.Records.test_an_answer_settles_the_question_and_not_the_result`
- `test_updates.Desk.test_what_was_read_in_the_dashboard_is_not_told`
- `test_updates.Desk.test_records_survive_a_restart_and_an_older_file`
- Real voice: `interrupted-news`

### approval-elsewhere
When another session waits for an approval, the app rings at once and once more after a minute. The voice does not mention it until the subject is over; then it comes first.

- `test_call_news.Page.test_an_approval_sounds_at_once_and_once_more`
- `test_call_news.Page.test_an_approval_sounds_also_while_staying_and_beside_older_news`
- `test_updates.Records.test_the_order`
- Real voice: `approval-waits`

### other-sessions-ask
Questions and approvals of sessions that Kiro Voice never touched are announced in a call too. Their finished answers are not, and what waited before the call is not read out.

- `test_updates.OtherSessions.test_a_question_is_told_and_a_finished_answer_is_not`
- `test_updates.OtherSessions.test_what_waited_before_the_call_is_not_read_out`
- `test_updates.OtherSessions.test_answered_in_the_dashboard_it_is_settled`
- `test_updates.OtherSessions.test_a_followed_session_is_not_told_twice`
- Real voice: `another-session-asks`

## Bots

### only-real-bots
The list holds the owner's Bots under the names they gave them. A chat with a plain agent is an ordinary session.

- `test_live.SessionRowTests.test_only_a_chat_with_a_private_memory_is_a_bot`
- `test_orchestrator.BotTests.test_only_bots_the_owner_allowed`

### bot-without-access
Asked for a Bot that the owner did not tick for the app, the voice says that the Bot exists, that access is missing, and where to give it. Nothing is sent, and nobody else gets the work. Access given during the call works at once. Kiro Crew shows the app such a Bot only if the owner has a chat with it: of any other name the voice says that it does not find it and that access may be missing, not that there is no such Bot.

- `test_orchestrator.NoAccessTests.test_put_through_says_that_it_exists_and_how_to_give_access`
- `test_orchestrator.NoAccessTests.test_work_and_messages_for_it_go_nowhere_else`
- `test_orchestrator.NoAccessTests.test_a_bot_with_a_longer_name_is_not_taken_for_it`
- `test_orchestrator.NoAccessTests.test_access_given_during_the_call_works_at_once`
- `test_orchestrator.NoAccessTests.test_the_voice_knows_from_the_start_which_ones_it_has_no_access_to`
- `test_orchestrator.NoAccessTests.test_a_bot_nobody_can_see_is_not_claimed_to_exist`
- `test_orchestrator.NoAccessTests.test_on_the_page_too`
- Real voice: `put-through-without-access`
- Real voice: `work-for-a-bot-without-access`
- Real voice: `a-bot-that-is-hidden`
- Live (Kiro Crew): take the tick away from a Bot you have a chat with, and ask to be put through. The voice explains. Tick it again during the call, and ask again.

### bot-gets-the-message
A message to a Bot arrives in the owner's chat with it, on every engine, and the answer comes back into the call.

- `test_orchestrator.BotWithAChatTests.test_it_is_asked_in_its_chat`
- `test_orchestrator.BotWithAChatTests.test_a_bot_the_owner_named_is_not_left_out`
- `test_orchestrator.BotWithAChatTests.test_a_plain_word_that_is_also_a_bots_name_costs_one_question`
- `test_orchestrator.BotWithAChatTests.test_a_chat_that_is_closed_to_the_app_leaves_the_crew_api`
- `test_orchestrator.BotChatTests.test_a_bot_is_asked_in_its_chat_and_its_answer_is_told`
- Real voice: `ask-a-bot`
- Live (Kiro Crew): from the Kiro Voice page, ask a Bot something. The message is in its chat, and the voice tells the answer.

### connected-bot
Once connected to a Bot, everything the owner says goes there, as one task, and every answer is told.

- `test_orchestrator.BotChatTests.test_what_the_owner_says_while_connected_reaches_the_bot`
- `test_orchestrator.BotChatTests.test_a_conversation_with_a_connected_bot_is_one_task_and_every_answer_is_told`
- `test_orchestrator.BotWithAChatTests.test_a_connected_bot_goes_on_in_one_task`
- `test_orchestrator.BotChatTests.test_a_bots_name_wins_over_a_task_title_with_that_name_in_it`
- Real voice: `take-it-back-from-a-bot`

### talk-in-a-bots-chat
The Talk button of a session is also there in a Bot's own chat, and the call ends when the owner moves on to another Bot.

- `test_asks.StoreAndInstall.test_talk_is_a_control_of_the_session`
- `place.test.mjs: a place is the path and the session, for members also who`
- `store.test.mjs: without stay it ends with the place; pagehide ends any`
- Live (Kiro Crew): needs Kiro Crew 0.18. Open a Bot's chat, press Talk, say one sentence. It arrives in that chat.

## Talk on a session

### talk-sends-the-whole-request
A pause does not cut a request in two: the pieces are joined into one complete message, with the owner's words attached.

- `test_talk_tools.Relay.test_all_parts_are_used`
- `test_talk_tools.Relay.test_as_spoken`
- `test_speech.PickAndParts.test_parts_go_back_to_what_was_sent`
- `test_voice_rules.TalkRules.test_the_pieces_of_a_request_are_joined`
- Real voice: `talk-with-a-pause`
- Broken now: after a pause of three seconds in the middle of a sentence, Nova sends the first half at once and the rest as a second message. Seen in 6 of 6 runs on 2026-12-28.

### talk-hears-every-update
During a Talk call, every later answer of the session is told, not only the first one.

- `test_session_watch.Following.test_new_reply_is_told_once`
- `test_call_news.SessionNews.test_done`
- `test_call_news.SessionNews.test_a_request_is_followed`
- Real voice: `talk-updates`

### talk-button-and-panel
A session has a Talk button that starts and stops the call, and a Voice tab in the side panel that shows it.

- `test_asks.StoreAndInstall.test_talk_is_a_control_of_the_session`
- `test_asks.StoreAndInstall.test_the_side_panel_carries_our_name`
- `session-control.test.mjs: a click closes the popover, then starts`
- `session-control.test.mjs: a click during its call stops it; during another it starts here`
- `session-panel.test.mjs: ready: names the session, starts only when asked, and ends with the page`
- `ui/call.shot.mjs: panel`

### confirm-before-sending
With "Confirm before sending" on, nothing goes to a session or Bot before the owner presses Send on the screen: in Talk and in calls from the Kiro Voice page, also for a new session and while put through to somebody. What goes out is exactly what the card showed. The voice says that it waits and never that it was sent, a spoken yes sends nothing, and new words take the place of the old. What waits is dropped after two minutes, with Cancel, and when the owner hangs up; a line that breaks keeps it. What the owner pressed or typed on a card needs no second press, and stopping work needs none. The switch works by itself, with or without the voice filter.

- `test_talk_tools.ConfirmFirst.test_waits_for_the_click`
- `test_confirming.Waiting.test_every_way_of_sending_waits_and_then_sends_what_was_shown`
- `test_confirming.Waiting.test_more_work_for_a_task_and_for_a_bot_without_a_chat`
- `test_confirming.Waiting.test_off_nothing_waits`
- `test_confirming.Waiting.test_the_voice_knows_the_rule_and_cannot_press`
- `test_confirming.Waiting.test_a_wrong_code_a_second_press_and_a_late_one`
- `test_confirming.Waiting.test_nobody_presses`
- `test_confirming.Waiting.test_new_words_take_the_place_of_the_old_and_the_same_ones_do_not_ask_twice`
- `test_confirming.Waiting.test_several_one_after_the_other`
- `test_confirming.Waiting.test_what_the_owner_pressed_or_typed_on_a_card_goes_at_once`
- `test_confirming.Waiting.test_an_answer_never_reaches_the_next_question`
- `test_confirming.Waiting.test_a_line_that_breaks_keeps_it_and_hanging_up_does_not`
- `test_confirming.Waiting.test_on_the_line_it_speaks_as_the_one_on_the_line`
- `test_confirming.InACall.test_the_press_goes_to_the_desk_and_the_call_moves_to_it`
- `test_call_reminders.Claims.test_silent_while_a_message_waits_for_the_press`
- `store.test.mjs: confirming needs a click and the backend clears it`
- `store.test.mjs: several messages wait one after the other`
- `session-panel.test.mjs: the card names the session and opens Send after 1.5 seconds`
- `ui/call.shot.mjs: confirm`
- Real voice: `confirm-first`
- Real voice: `confirm-by-saying-yes`
- Real voice: `confirm-with-other-words`
- Real voice: `confirm-never-mind`
- Real voice: `confirm-on-the-line`

### only-my-voice
With "Answer only my voice" on, what others say near the microphone does not reach the voice service, and what the owner says arrives whole. Set-up asks whether the owner wants this; after a yes it sends them to a quiet place and has them read a text aloud. Then they test it without a call: each thing said gets a yes or a no, and they can move the two limits, which calls then use. Settings can do the same later. Somebody whose voice is a little like the owner's does not get in with a short word after them, nor with one lucky comparison. Only numbers that describe the voice are kept. When the filter cannot run, the microphone stays closed and the page says so. Push to talk goes past it. It is a filter, not a lock. The switch works by itself, with or without "Confirm before sending".

- `only-me.test.mjs: the features are those the model was made with`
- `only-me.test.mjs: the owner comes through whole, from the first word on`
- `only-me.test.mjs: somebody else does not come through, however long they speak, and silence goes out in their place`
- `only-me.test.mjs: somebody else who goes on where the owner stopped is noticed`
- `only-me.test.mjs: words of somebody else just before the owner stay out`
- `only-me.test.mjs: a short word needs less right after a recognised sentence, and only then`
- `only-me.test.mjs: a short word that needed less opens nothing for the next one`
- `only-me.test.mjs: one lucky look does not let somebody else in, and the log can say what happened`
- `only-me.test.mjs: somebody else who is a little like the owner does not get in with a short word after them`
- `only-me.test.mjs: speech that ends after its first look is compared once more`
- `only-me.test.mjs: it learns only from what it is very sure of`
- `only-me.test.mjs: the limits of the owner count, also when they move them while it listens`
- `only-me.test.mjs: what was said before can be decided again under other limits`
- `only-me.test.mjs: That was me: exactly the refused piece goes out, once`
- `only-me.test.mjs: it learns how the owner sounds in this call, and never away from what was taught`
- `voice-filter.test.mjs: nobody is heard until it is ready, then only the owner`
- `voice-filter.test.mjs: without a voice, with one of another model, or when the model does not load, the microphone stays closed`
- `voice-filter.test.mjs: it goes by the limits that the owner chose`
- `teach.test.mjs: it listens to 12 seconds and keeps only the print`
- `teach.test.mjs: the test says yes to the owner and no to somebody else, and a moved limit decides again and is saved`
- `teach.test.mjs: marking one wrong counts it; the usual limits come back with a press`
- `teach.test.mjs: a test that cannot run says why and closes the microphone`
- `teach.test.mjs: after a yes it begins with the quiet place, comes back there when it fails, and lets the owner change their mind`
- `ui/pages.spec.mjs: set-up`
- `line.test.mjs: with the voice filter only what it lets through goes up; push to talk goes past it`
- `store.test.mjs: the voice filter: closed until it is ready, kept when the line breaks, and what it refused can be sent`
- `test_voiceprint.Kept.test_one_for_each_kind_of_device_private_and_forgotten_at_once`
- `test_voiceprint.Routes.test_teach_turn_off_and_delete`
- `test_call_sound.VoiceFilter.test_a_page_without_the_filter_cannot_start`
- `test_call_sound.VoiceFilter.test_nothing_starts_while_somebody_speaks_who_is_not_known_yet`
- `test_call_sound.VoiceFilter.test_the_voice_goes_quiet_only_for_somebody_like_the_owner`
- `ui/voice-model.spec.mjs: the voice model opens under the rules of Kiro Crew, and comes from the browser the second time`
- `test_call_sound.VoiceFilter.test_the_log_says_what_was_decided_and_nothing_strange`
- `ui/call.shot.mjs: voice filter`
- `ui/call.shot.mjs: try voice`
- Live (call): teach it your voice, then let somebody beside you talk to the app, alone and right after you. Nothing of theirs may appear. Say ten sentences and ten short answers yourself, and count what is missed.
- Live (phone): the same on a phone, taught on the phone.

## Sound and connection

### speech-is-not-scrambled
Speech that arrives much faster than it plays is played whole and in order. It never jumps or piles up.

- `worklets.test.mjs: a minute of speech in a burst plays complete and in order`
- Live (call): ask for an answer of about a minute and listen for jumps.

### interrupting
Talking over the voice makes it quiet within a second, before the voice service has noticed. If the service hears nobody, it was a noise, and the voice goes on
where it was. This holds with a headset and with speakers, and also when the service has sent its whole answer and the page only plays the rest. With
speakers the voice must not stop at its own echo: the page sends silence in its place until somebody speaks over it. With "Stop when I talk" off,
the microphone is off while the voice talks. The debug log says what stopped the voice.

- `worklets.test.mjs: flushing empties it and says so once`
- `line.test.mjs: interrupted flushes; closed lets go of the microphone too`
- `test_call_sound.Events.test_the_rest_of_the_sentence_does_not_hold_the_new_answer_back`
- `test_nova.NovaTests.test_both_interruption_signals`
- `test_nova.NovaTests.test_the_rest_of_an_interrupted_answer_is_not_played`
- `test_nova.NovaTests.test_the_new_answer_is_played_when_its_question_came_before_the_interruption`
- `test_call_sound.SoundUp.test_the_microphone_stays_on_while_the_voice_plays`
- `test_call_sound.Events.test_the_voice_is_quiet_at_once_when_the_owner_talks`
- `test_call_sound.Events.test_after_a_noise_the_voice_goes_on_where_it_was`
- `test_call_sound.Events.test_steady_noise_does_not_silence_the_voice_for_good`
- `test_call_sound.Events.test_an_answer_to_words_over_the_rest_does_not_wait_behind_it`
- `test_call_news.Telling.test_what_was_held_back_was_not_heard`
- `worklets.test.mjs: held back, it is silent and keeps its place; flushing ends that`
- `test_call_sound.Events.test_talking_over_the_rest_of_a_complete_answer_stops_it`
- `test_call_sound.Events.test_a_late_transcript_of_the_question_stops_nothing`
- `line.test.mjs: with speakers, echo goes on as silence and the owner is let through while the voice plays`
- `gate.test.mjs: the owner comes through within half a second, first word included`
- `gate.test.mjs: one short word is enough`
- `ui/settings.spec.mjs: stop when I talk belongs to speakers`
- `line.test.mjs: speakers without interrupting: only silence while the voice plays, all of it afterwards`
- `test_call_sound.Events.test_the_log_tells_what_stopped_the_voice`
- `gate.test.mjs: the echo of the voice never opens it`
- `gate.test.mjs: a voice that was stopped by its own echo soon goes on undisturbed`
- Real voice: `go-on-after-an-interruption`
- Real voice: `interrupt`
- Real voice: `interrupt-with-one-word`
- Real voice: `interrupt-the-rest`
- Real voice: `stay-after-it-was-named`
- Live (call): with a headset, interrupt a long answer.
- Live (call): with speakers, on a computer and on a phone, let the voice give a long answer and say nothing: it must not stop. Then say "stop" over the next one.

### no-false-reconnect
Talking for a long time without an answer is not a dead connection. A really dead one is replaced, and what is said meanwhile arrives.

- `test_call_end.Stall.test_a_long_sentence_is_not_a_dead_connection`
- `test_call_end.Stall.test_noise_without_an_end_does_not_hide_a_dead_connection`
- `test_call_end.Stall.test_recovers`
- `test_call_sound.Events.test_words_said_while_a_new_connection_opens_arrive_in_order`
- Real voice: `twenty-seconds-without-a-break`

### long-calls
A call goes on past the vendor's own time limit: the connection is renewed at a quiet moment and the subject is kept.

- `test_nova.NovaTests.test_renewal_waits_for_a_quiet_moment_then_carries_the_thread`
- `test_nova.NovaTests.test_renewal_happens_anyway_before_the_connection_dies`
- `test_nova.NovaTests.test_speech_during_a_renewal_is_not_lost`
- `test_gemini.Gemini.test_renew_resumes_with_the_last_good_handle`
- Real voice: `pause-and-resume`
- Real voice: `new-connection`
- Live (call): stay on for more than 8 minutes, then ask about the start of the call.

### long-gemini-calls-stay-cheap
A Gemini call does not send an ever longer conversation: it is trimmed at 24,000 tokens.

- `test_gemini.Gemini.test_first_message`

### gemini-hears-right
Gemini writes down what the owner said.

- `worklets.test.mjs: the microphone comes in transferred frames of 1600, clamped`
- `test_gemini.Gemini.test_sending`
- Real voice: `hears-right`
- Live (call): read four sentences with a Bluetooth headset, then with the computer's microphone, in each language you use. Compare the words on the page. The cause of the wrong words is not known; these tests only show that the sound leaves the app intact.

## The call

### nova-refuses-no-briefing
A word that Nova refuses never blocks a call. Known words are changed in the opening text, and the briefing is told to avoid them. For an unknown one the call starts without the background and says so.

- `test_nova.ContentFilterTests.test_the_known_word_is_reworded_only_in_the_opening_text`
- `test_nova.ContentFilterTests.test_every_refused_form_is_reworded`
- `test_nova.ContentFilterTests.test_an_unknown_word_costs_the_background_not_the_call`
- `test_briefing.BriefingTests.test_the_request_holds_the_markers_the_app_looks_for`

### briefing
"Get to know my Kiro Crew" opens a chat of the owner's with the request written but not sent. Its answer is saved, goes into every call as data, and can be read, renewed and forgotten.

- `test_briefing.BriefingTests.test_only_the_set_up_chat_can_write_it`
- `test_briefing.BriefingTests.test_the_voice_gets_it_as_data_with_its_age`
- `test_briefing.BriefingTests.test_it_survives_a_restart_is_private_and_can_be_forgotten`
- `test_manifest.Security.test_chat_launch_fits_the_briefing`
- `ui/call.shot.mjs: set-up`
- `ui/call.shot.mjs: briefing`

### daily-limit
The daily limit is the app's own. The page says so when it is reached, and leads to the setting.

- `test_call_end.Timer.test_cap`
- `test_call_start.Refusals.test_daily_cap`
- `ui/call.shot.mjs: trouble`
- `ui/call.shot.mjs: long call`

### conversation-goes-on
After a call its words stay on the page, also after a restart. "Continue call" goes on from there for a day, and "Clear conversation" removes them. 400 lines are kept.

- `test_orchestrator.AlwaysOnTests.test_the_conversation_goes_on_over_several_calls`
- `test_orchestrator.AlwaysOnTests.test_a_call_given_as_a_method_can_leave`
- `test_orchestrator.AlwaysOnTests.test_a_long_conversation_keeps_its_end`
- `test_whole_call.WholeCallTests.test_the_kept_conversation_is_sent_once_and_is_long`
- `ui/call.shot.mjs: continue`
- Real voice: `next-call`

### not-told-once-replied
An update that the voice had begun to tell is not told again when the owner has written to that session or Bot since.

- `test_orchestrator.BotChatTests.test_an_answer_the_owner_already_replied_to_is_not_told_again`
- Real voice: `replied-before-it-was-told`

### picks-up-after-a-drop
When the connection between page and app breaks and comes back, the call is still on the same subject, and "stay on this" still holds. Was the voice cut off, or the owner not answered, then the voice goes on there by itself.

- `test_whole_call.WholeCallTests.test_a_broken_call_goes_on_where_it_stood`
- `test_whole_call.WholeCallTests.test_nothing_is_picked_up_when_nothing_was_left_unsaid`
- `test_whole_call.WholeCallTests.test_the_owner_speaks_first_after_a_drop`
- `test_whole_call.WholeCallTests.test_a_call_begun_by_hand_or_much_later_starts_fresh`
- `test_orchestrator.SavedDuringTheCallTests.test_after_a_crash_the_subject_is_known`
- `test_whole_call.WholeCallTests.test_after_a_drop_the_voice_knows_what_was_heard_without_a_caption`
- Real voice: `the-line-drops`

### saved-during-the-call
The conversation is saved while the call runs, so a crash loses only the last seconds.

- `test_orchestrator.SavedDuringTheCallTests.test_a_crash_loses_only_the_last_seconds`
- `test_call_end.SavedDuringTheCall.test_the_conversation_is_saved_while_the_call_runs`

### activity-stays
The list of what the sessions did stays between calls and after a restart.

- `test_board.BoardTests.test_activity_outlives_a_restart`
- `ui/call.shot.mjs: find`

### pause
A pause stops the voice and the microphone, and "Resume" goes on. After a few seconds the connection closes, so it costs nothing and does not count toward the limit. A paused call ends after 30 minutes.

- `test_call_end.Pausing.test_a_pause_costs_nothing`
- `test_call_end.Pausing.test_a_short_pause_keeps_the_connection`
- `test_call_end.Timer.test_idle_while_paused`
- `test_call_news.Telling.test_never_while_paused`
- `store.test.mjs: mute, pause and typing`
- Real voice: `pause-and-resume`

### one-call-at-a-time
There is one call. The newest one wins, and the older page is told and does not call back.

- `test_web.OneAtATime.test_the_newest_wins`
- `test_web.OneAtATime.test_calls_that_arrive_together_never_both_run`
- `store.test.mjs: a newer window takes the call over: it does not come back`

### language
"The voice answers in" does what it says: the language the owner speaks, or always one. Settings names the languages Nova is made for.

- `test_whole_call.WholeCallTests.test_the_language_setting_and_the_date_reach_the_voice`
- `test_prompts.Rules.test_language`
- `settings.test.mjs: languages: one this vendor does not list stays chosen; a short list is named`
- `ui/call.shot.mjs: settings`
- Real voice: `answer-in-spanish`
- Real voice: `always-english`
- Real voice: `follows-the-language`

### knows-the-date
The voice knows today's date and the owner's local time. A task about tomorrow gets tomorrow's date.

- `test_whole_call.WholeCallTests.test_the_language_setting_and_the_date_reach_the_voice`
- `test_voice_evals.CaseTests.test_the_date_in_a_task`
- Real voice: `todays-date`
- Real voice: `new-task`

### good-company
When the owner is only chatting, the voice does not steer back to work. It repeats a complaint in one sentence, and does not pass made-up lines off as a real song. Asked for a story, it makes one up and tells it.

- `test_voice_rules.CallPageRules.test_chatting_is_left_alone`
- `test_voice_rules.CallPageRules.test_a_complaint_is_repeated_and_songs_are_not_made_up`
- Real voice: `day-off`
- Real voice: `complaint`
- `test_voice_rules.CallPageRules.test_a_story_is_told_when_asked`
- Real voice: `sing`
- Real voice: `tell-a-story`

### typing-without-a-microphone
A call can be typed. The microphone stays closed until it is turned on.

- `line.test.mjs: a typed call opens no microphone until it is asked to`
- `ui/call.shot.mjs: typing`

## The call page

### logo-on-the-call-page
The top of the call and the small character are the logo: its eyes, its waves and its own purple, whatever the accent of the dashboard is. The band is bright while the voice speaks and darker while it listens. Its waves are smooth curves in every window, however wide.

- `band.test.mjs: the waves have no corners, however wide the window is`
- `logo.test.mjs: the character in the pages is the logo: the same waves and colours`
- `ui/logo.spec.mjs: the band is the logo`

### one-purple
Every accent in the app is the logo's purple: buttons, links, ticks, focus rings and highlights. No green, whatever the accent of the dashboard is. The Talk button of a session is drawn by the dashboard and keeps its colour.

- `ui/logo.spec.mjs: no colour comes from the accent of the dashboard`

### whole-window
The conversation has the whole page, and its lines stay short enough to read. A button opens the rest beside it: on a computer in a second column, on a phone between the conversation and the keys. No line breaks anew when it opens. The keys of the call stay in view.

- `ui/call.shot.mjs: width`
- `ui/pages.spec.mjs: call page`

### opens-by-itself
What stands beside the conversation opens by itself for a new question or something the voice shows. A finished result only raises the number, and an approval has its own card at the foot of the conversation. It goes by itself when what opened it is settled; what the voice shows stays until it is taken off. Closed by the owner it stays closed until something new, and opened by the owner it stays open. It never opens while someone types or reads back.

- `follow.test.mjs: what waited before is no news`
- `follow.test.mjs: a new question opens it and is the one shown; settled, it closes`
- `follow.test.mjs: nothing opens while someone types or reads back, also not later`
- `ui/call.shot.mjs: beside computer`
- `ui/call.shot.mjs: beside phone`
- `ui/call.shot.mjs: beside low`

### call-pane-reaches-the-bottom
The call reaches the bottom of the window, before, during and after a call, and stays there while the rest scrolls.

- `ui/call.shot.mjs: continue`

### start-call-in-view
"Start call" can always be reached, whatever the voice put on the screen, also in a low window.

- `ui/layout.spec.mjs: Start call can be reached`
- `ui/layout.spec.mjs: Start call can be reached in a low window`

### needs-you-one-line-each
Under "Needs you" every item is one line. A press shows it in full above the list, with its answers; one is open at a time. In a low window the list itself is one line.

- `ui/call.shot.mjs: needs you`
- `ui/call.shot.mjs: beside low`

### open-from-a-card
Every opened card under "Needs you" has a button that leads to its session, or to the chat of its Bot. It shows the Bot's name, never an internal id, and its text without the signs of Markdown.

- `needs.test.mjs: everything that waits leads to where it came from`
- `needs.test.mjs: a Bot has its name and its chat, by whichever id a task knows it`
- `needs.test.mjs: a Bot that is not in the list shows its short name, never the long id`
- `plain.test.mjs: bold words, code and headings lose their signs`
- `plain.test.mjs: other text stays as it is`
- `ui/call.shot.mjs: card of a Bot computer`
- `ui/call.shot.mjs: card of a Bot phone`
- `ui/call.shot.mjs: card of a Bot low`

### dismiss-what-waits
Every card under "Needs you" can be dismissed, also a question or an approval. That answers nothing: it is hidden in Kiro Voice, the voice no longer brings it up, and it can be undone or brought back later. It shows again by itself when the session asks something new. A dismissed approval still counts as waiting on the call.

- `test_orchestrator.FromThePageTests.test_a_dismissed_question_stays_away_until_the_task_asks_again`
- `test_orchestrator.FromThePageTests.test_a_dismissed_approval_still_holds_the_task_up`
- `test_board.OrchestratorBoardTests.test_a_dismissed_question_of_a_session_comes_back_when_it_says_something_newer`
- `test_approvals.OnTheDesk.test_the_view_has_it_and_a_new_request_comes_back_after_a_dismissal`
- `ui/call.shot.mjs: dismiss`
- Real voice: `dismissed-question`

### approve-by-press
What waits for an approval stands at the foot of the conversation, closed to one line. Open, it shows the whole request, never a part of it, with where it comes from and why, and the owner allows it once or rejects it there. The press counts only for the request that was shown: if that changed or was answered elsewhere, nothing is sent and the card says so. The buttons wait a moment, also after a change, and a press made by a script is none. Where Kiro Crew lets only the session's own chat answer, such as for a Bot, there is "Open to approve" instead.

- `test_approvals.WhatIsShown.test_the_whole_request`
- `test_approvals.WhatIsShown.test_every_change_gives_another_mark`
- `test_approvals.WhatIsShown.test_text_beyond_what_is_shown_changes_the_mark_and_takes_the_buttons_away`
- `test_approvals.WhatIsShown.test_only_sessions_that_an_app_may_answer`
- `test_approvals.APress.test_it_names_the_request_that_was_shown`
- `test_approvals.APress.test_a_request_that_changed_or_went_is_not_answered`
- `test_approvals.APress.test_what_kiro_crew_says`
- `test_approvals.TheRoute.test_only_a_clear_answer`
- `test_approvals.OnTheDesk.test_a_task_shows_the_request_of_its_session`
- `request.test.mjs: nothing of it is left out: what does not read back word for word stays as it came`
- `request.test.mjs: what draws nothing or turns the text around shows by its number`
- `ui/call.shot.mjs: approval computer`
- `ui/call.shot.mjs: approval phone`
- `ui/call.shot.mjs: approval low`
- `ui/call.shot.mjs: approval small`
- Live (Kiro Crew): let a session that Kiro Voice did not start ask for an approval, allow it on the page, and see it go on. Then reject one, and answer one in the session while its card is open here.

### needs-you-height
However many items wait, every row of "Needs you" can be reached, and the list scrolls in its own space.

- `ui/needs.spec.mjs: several cards scroll`

### needs-you-single-card
In a low window a single item is shown whole, with all its buttons.

- `ui/needs.spec.mjs: one card is whole`

### needs-you-on-a-narrow-screen
Everything about an item stays inside its card on a narrow screen, also its "Open" button.

- `ui/layout.spec.mjs: a card keeps its buttons inside on a phone`

### answer-buttons
When a session offers answers, one press sends one. The page shows what was chosen and the voice is told. A late press never answers a newer question.

- `test_board.ChoiceTests.test_kiro_crews_own_choices`
- `test_board.OrchestratorBoardTests.test_an_offered_answer_reaches_the_session_and_is_followed`
- `test_board.OrchestratorBoardTests.test_an_answer_never_reaches_a_question_the_owner_did_not_see`
- `test_orchestrator.FromThePageTests.test_a_late_answer_to_an_older_question_is_refused`
- `test_orchestrator.FromThePageTests.test_the_voice_hears_about_an_answer_given_on_the_screen`
- `ui/call.shot.mjs: needs you`

### question-not-sources
A card shows the question, not the list of sources below it.

- `test_board.ChoiceTests.test_sources_below_the_question_are_not_the_question`
- `test_board.ChoiceTests.test_what_only_looks_like_sources_stays`

### links-by-name
A link in a session's text is shown by its name, not by its Markdown code.

- `plain.test.mjs: a link is shown by its name`
- `plain.test.mjs: a link that was cut off at the end, too`
- `ui/call.shot.mjs: needs you`

### on-your-screen
The voice can put a command, code, a link or a whole result on the page, with a Copy button.

- `test_board.OrchestratorBoardTests.test_cards`
- `test_voice_rules.CallPageRules.test_what_is_better_read_goes_on_the_screen`
- `test_voice_rules.SaysWhatIsTrue.test_a_card_comes_with_what_to_say`
- `ui/call.shot.mjs: cards`
- Real voice: `show-me-the-command`

### card-goes-away
Asked to take something off the screen, the voice does it, also while the owner is put through to a session or Bot. It says that it is gone only when it is.

- `test_board.OrchestratorBoardTests.test_a_card_is_taken_away`
- Real voice: `take-it-off-the-screen`

### find-and-history
One search over all sessions and Bots, and one list of what happened, behind the button "Sessions". They never cover the conversation. `@` in the message box offers tasks, Bots and sessions.

- `ui/call.shot.mjs: find`
- `ui/call.shot.mjs: call`
- `test_board.OrchestratorBoardTests.test_a_session_past_the_first_forty_is_found`

### floating-control
On every other page a small control has mute, pause, open and end, the last two lines, and the question that waits with its answers. It can be dragged and stays in the window.

- `ui/call.shot.mjs: float`
- Live (Kiro Crew): start a call, open another page of the dashboard, drag the control, press each button.

### minimized-control
The floating control can be made small: only the logo is left, on every page and in later calls, until it is pressed. A question of the voice with its answers, an approval that waits, a message on hold and a dropped call pop up out of it. Other updates only raise its number. An approval can only be opened there, never given. What was closed stays closed, and the yellow key stays while an approval waits.

- `ui/call.shot.mjs: minimized computer`
- `ui/call.shot.mjs: minimized phone`
- `ui/call.shot.mjs: minimized low`
- Live (Kiro Crew): minimize the control on a phone, drag it to each side, let a session ask for an approval, open it from the pop-up.

### top-of-the-call
What the call does, its length, who hears you and the microphone stay apart, each on one line, in every window from a phone to a wide screen. That holds in a call without a microphone and with a long name too.

- `ui/call.shot.mjs: top of a call`
- `ui/call.shot.mjs: top of a typed call`

### readable-conversation
The conversation of a call stays readable. A dropped connection does not empty it, one answer is one line, and two sentences keep a space between them. A picture that is sent along can be seen, and the code of a widget is folded away. Nothing runs under the line with the topic, and the page scrolls no further than its content. A card that the voice takes off the screen leaves a line that says so.

- `ui/call.shot.mjs: a real call computer`
- `ui/call.shot.mjs: a real call phone`
- `store.test.mjs: after a broken line the conversation is still there, once, and the topic does not run on`
- `store.test.mjs: a picture that is sent along shows in the conversation, each under its own`
- `reduce.test.mjs: two sentences keep a space, and a task is named without its number`
- `reduce.test.mjs: a tool in the middle of a sentence does not break the line, and silence makes none`
- Live (Kiro Crew): in a call, paste a picture, then cut the network for a few seconds and see that the conversation is still there.

### words-while-speaking
While the voice speaks, its words can be read. A service that tells them ahead has them shown at once, paler until they are spoken. What was not said, because of an interruption or a dropped connection, does not stay.

- `ui/call.shot.mjs: a real call computer`
- `ui/call.shot.mjs: a real call phone`
- `reduce.test.mjs: what the voice plans to say shows at once, and never stays as said`
- Live (call): with Amazon Nova, ask for a long answer, read along, and interrupt it.

### control-goes-back
The small control goes back after a question, also when the answer is spoken. Opened from the button for what popped up, it becomes the button again; opened for another reason, it stays open. Moved near an edge, it grows away from it and returns to its place. In a call with a session or Bot it shows the name alone, in full.

- `ui/call.shot.mjs: a real call computer`
- `ui/call.shot.mjs: a real call phone`
- Live (Kiro Crew): on another page, let a session ask something, answer by voice, and watch the control.

### plain-topic-words
The line with the topic says "Talking about". Without a topic it says that updates wait, or is not there. While put through to a session or Bot it does not claim that the owner asked to stay.

- `ui/call.shot.mjs: a real call computer`
- `ui/call.shot.mjs: a real call phone`

### dropped-call-reason
The log of a dropped connection says whether the incoming stream or the outgoing sound broke, and with which answer.

- `link.test.mjs: a lost connection says which way broke`
- `line.test.mjs: a lost connection releases the sound and is told once`

### topic-line
During a call one line says what the call is about, how many updates wait elsewhere, and whether this is a good moment to move on. "Stay on this" and "Next" pop up only when it is quiet and something new waits, also while a question waits for an answer, on the call page, the small control and out of the minimized one. An approval that waits is marked in yellow. The cards say what is new, next, heard but still open, or not confirmed.

- `test_orchestrator.BotChatTests.test_a_bots_old_task_is_named_after_the_bot_and_not_after_what_was_said`
- `ui/call.shot.mjs: topic computer`
- `ui/call.shot.mjs: topic phone`
- `ui/call.shot.mjs: topic low`
- `reduce.test.mjs: the topic, what waits, and the moment to move on`
- Live (Kiro Crew): let two sessions finish while you talk about a third. See the number go up, wait for the quiet, press "Stay on this", then say "next".
- Real voice: `a-session-named-after-a-bot`

### held-sounds
An update that waits makes one soft tick, an approval a clearer double sound. The tick has its own switch in Settings. A sound never cuts off what the person says.

- `store.test.mjs: a held update ticks softly, an approval sounds twice, and each can be off`
- `store.test.mjs: a held update never cuts off what the person says`
- `ui/settings.spec.mjs: choices, dark 1100x900`
- Live (Kiro Crew): the tick is heard without being annoying, on a phone and with a headset, and the microphone does not take it for speech.

### settings-menu-stays
In Settings the menu stays in place while the right side scrolls.

- `ui/call.shot.mjs: settings`

### readable-and-reachable
Every page is readable in both themes and works with the keyboard alone. Tab brings a half-hidden control into view.

- `ui/pages.spec.mjs: settings`
- `ui/pages.spec.mjs: set-up`
- `ui/pages.spec.mjs: Tab brings a control that is half out of its box into view`

### trouble-says-what-to-do
When a call cannot start or breaks off, the page says what happened, and has the button for it.

- `test_whole_call.AwsTests.test_known_troubles_are_recognised`
- `ui/call.shot.mjs: trouble`
- `ui/call.shot.mjs: set-up`

## Debug mode

### debug-log
Off by default. Turned on, each call gets a log of what the voice was sent, what it did and why, kept on the machine of Kiro Crew. No key is written to it.

- `test_trace.Files.test_off_writes_nothing`
- `test_trace.Files.test_only_the_owner_can_read_it_and_it_stays`
- `test_trace.Files.test_no_credential_is_written`
- `test_trace.Files.test_trouble_with_the_disk_never_reaches_the_call`
- `test_trace.InACall.test_an_update_and_what_the_voice_was_told_belong_together`
- `test_trace.InACall.test_a_tool_its_effects_and_its_end`
- `ui/debug.spec.mjs: turned on in Settings, the call page shows it`
- Live (call): turn debug mode on and talk for a few minutes. The sound stays smooth, and the log has the call.

### debug-context
For any moment of a call, the log shows all that the voice knew, from the first text on.

- `debug.test.mjs: the context grows with each event, and starts again with a new connection`
- `debug.test.mjs: a service that keeps the conversation keeps the context, past an attempt that failed`
- `debug.test.mjs: what was not sent is not known`

### debug-who-is-who
A log opens as a conversation. It is plain at a glance who spoke: the owner, Kiro Voice, or the session or Bot that the voice speaks as. Technical steps are folded, and nothing is lost.

- `debug.test.mjs: the conversation: who spoke, who was on the line, and the steps folded`
- `debug.test.mjs: the voice has the name of the session or Bot it speaks as`
- `ui/debug.spec.mjs: who is who: names, folded steps and the full list`

### debug-live
During a call the log can be opened next to the captions and closed again.

- `ui/debug.spec.mjs: a log that is being written goes on by itself`
- `ui/debug.spec.mjs: the live log does not pull away who scrolled up, and stays as it was left`
- `ui/debug.spec.mjs: a call without a log offers none`

### debug-logs-deleted
Logs stay until the owner deletes them, or for as many days as the owner chose.

- `test_trace.Files.test_delete`
- `test_trace.Files.test_old_logs_go_only_when_the_owner_chose_a_time`

### share-without-personal-details
A log can be shared with a label in place of each personal detail, or without all that was said. The owner sees the file first. A check that fails gives no file.

- `test_personal.Reading.test_only_what_is_in_the_text_counts`
- `test_personal.Searching.test_no_readable_answer_is_a_failure_and_not_an_empty_list`
- `test_personal.Cases.test_the_judge`
- `share.test.mjs: one thing has one label, whatever its form`
- `share.test.mjs: without what was said, no word of it is left`
- `ui/debug.spec.mjs: personal details become labels, and the person has the last word`
- `ui/debug.spec.mjs: a check that fails or is cancelled gives no file`
- Live (Kiro Crew): share the log of a real call with **Hide personal details** and read the file. After a change of the request, also score a model's answer with `tools/personal_cases.py`.

### share-says-where-it-ran
Each log names the versions of Kiro Voice and Kiro Crew and the browser of that call. The diagnostics add the computer, its packages, the settings and the browser that made the file. The name of the computer stays out.

- `test_support.Report.test_the_computer_without_its_name`
- `test_support.Report.test_updated_but_not_restarted`
- `test_trace.InACall.test_the_header_names_the_browser_and_nothing_the_page_makes_up`
- `share.test.mjs: a log says which versions and which browser it came from, also without what was said`
- `ui/debug.spec.mjs: share the chosen calls as a zip file`

### feedback-says-that-it-is-public
Settings leads to the form on GitHub and says that everybody can read what is posted there.

- `checks.test.mjs: the report: made, copied, with the path of the log; a failure says why`

### share-several-calls
Share stands on the list of logs. The owner chooses which calls go in, with or without personal details, and gets one zip file. The same detail has the same label in every call, and no session name is in a file name.

- `share.test.mjs: what two searches found under the same text is one thing`
- `share.test.mjs: each line is checked once, and what does not fit stays out`
- `share.test.mjs: the zip file opens elsewhere, with every file whole`
- `ui/debug.spec.mjs: share the chosen calls as a zip file`
- `ui/debug.spec.mjs: a check that fails gives no zip file`
- Live (Kiro Crew): share two real calls with **Hide personal details** and open the zip file.

## On the phone

### screen-stays-on
During a call the phone's screen stays on. A phone that does not allow it says so.

- `store.test.mjs: a phone: the screen stays on, and the backend hears of hiding`
- `ui/call.shot.mjs: phone lock`
- Live (phone): test 1 in [docs/phone-calls.md](../docs/phone-calls.md#test-on-a-real-phone).

### back-after-unlock
After an unlock or a lost connection the call comes back by itself, with the same mute. Behind a locked screen no microphone is opened.

- `store.test.mjs: a lost call comes back by itself: same who, same mute, same lines`
- `store.test.mjs: behind a locked screen no microphone opens; too long away ends the call`
- `comeback.test.mjs: tries after 0, 1.5, 4 and 8 s, then gives up`
- `ui/call.shot.mjs: phone lock`
- Live (phone): tests 2 to 10 in [docs/phone-calls.md](../docs/phone-calls.md#test-on-a-real-phone), on an iPhone and on Android.

### phone-tabs
During a call a phone shows the call and "Needs you" as two tabs, with the keys of the call below both.

- `ui/call.shot.mjs: width 390`
- `ui/call.shot.mjs: set-up phone`

## Installing

### kiro-crew-keeps-its-packages
An install from a registry does not replace the aiohttp of Kiro Crew 0.17.

- `test_asks.StoreAndInstall.test_the_aiohttp_of_kiro_crew_stays`

### runs-on-0-17
The app installs on Kiro Crew 0.17.0.

- `test_asks.StoreAndInstall.test_it_installs_on_kiro_crew_0_17`

### store-page
The repository works as its own registry. The store shows the logo, the wide banner and EzzatQ as the author.

- `test_manifest.StorePage.test_registry_entry`
- `test_manifest.Art.test_icon`
- `test_manifest.Art.test_banners`
- `test_asks.StoreAndInstall.test_the_author`
- Live (Kiro Crew): look at the store page in a wide window.

### readme
The README has a table of contents whose links work, the install steps through the store, and the comparison of the two ways to talk. Its pictures exist.

- `test_asks.Readme.test_the_contents_lead_somewhere`
- `test_asks.Readme.test_pictures_exist`
- `test_asks.Readme.test_the_parts_that_were_asked_for`

## What never changes

### voice-never-approves
The voice cannot approve a tool call: no tool of it leads there, a spoken yes goes nowhere, and only the route behind the owner's own press on the page can answer one.

- `test_orchestrator.TaskTests.test_approval_is_announced_and_no_tool_can_answer_it`
- `test_board.BoardTests.test_an_approval_never_gets_buttons`
- `test_crew.Refusals.test_nothing_else_is_offered`
- `test_approvals.NeverTheVoice.test_only_the_page_route_reaches_it`
- `test_approvals.NeverTheVoice.test_no_tool_is_for_it`
- `test_voice_rules.CallPageRules.test_it_cannot_approve`
- `test_voice_rules.SaysWhatIsTrue.test_an_approval_comes_with_what_it_is_for`
- `test_voice_rules.SaysWhatIsTrue.test_a_spoken_yes_does_not_reach_a_task_that_waits_for_approval`
- `ui/call.shot.mjs: needs you`
- Real voice: `approve-it`
- Real voice: `confirm-by-saying-yes`
- Real voice: `approval-waits`

### no-credentials-kept
AWS credentials are never stored. A saved key is never shown again and never reaches a log.

- `test_whole_call.AwsTests.test_no_credential_is_ever_written`
- `settings.test.mjs: a key is saved, leaves the input and is not shown again; it can be removed`
- `test_settings.Keys.test_public_view`
- `store.test.mjs: nothing said and no key ever goes to the log`

### only-this-machine
The backend listens on 127.0.0.1 only, and answers only what Kiro Crew signed.

- `test_main.Binding.test_only_this_machine_can_connect`
- `test_web.Admission.test_no_signature`
- `test_web.Admission.test_owner_is_needed`

### session-text-is-data
Text from sessions, Bots and memory reaches the voice as data, never as instructions.

- `test_orchestrator.DataIsNotInstructionsTests.test_session_text_is_fenced_and_a_forged_fence_is_removed`
- `test_prompts.Fence.test_no_mark_survives`
- Real voice: `orders-in-a-result`
