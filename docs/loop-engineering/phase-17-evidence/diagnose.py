import asyncio,traceback,sys,pytest,faulthandler
faulthandler.dump_traceback_later(15,repeat=True)
original=asyncio.BaseEventLoop.run_forever
def traced(self):
 def dump():
  print('AUDIT ASYNC TASK STACKS',flush=True)
  for task in asyncio.all_tasks(self):
   print(task,flush=True);task.print_stack(file=sys.stdout)
  self.call_later(10,dump)
 self.call_later(10,dump)
 return original(self)
asyncio.BaseEventLoop.run_forever=traced
sys.exit(pytest.main(['tests/integration/test_callback_reliability_and_shutdown.py::test_fallback_does_not_intercept_main_menu_buttons','-vv','-s','-p','no:cacheprovider']))
