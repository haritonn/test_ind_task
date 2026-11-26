"""Runtime action logging and safe Allure integration for the Baucenter suite."""
import logging
from functools import wraps
from time import perf_counter

import allure_commons

from core.security import redactor

log = logging.getLogger('automation.baucenter.ui')


def logged_action(title):
    def decorate(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            started = perf_counter()
            log.info('ACTION %s', title)
            try:
                result = function(*args, **kwargs)
            except Exception as error:
                log.error('ACTION FAILED %s; exception=%s', title, type(error).__name__)
                raise
            log.debug('ACTION DONE %s; duration=%.3fs', title, perf_counter() - started)
            return result
        return wrapped
    return decorate


def sanitize_result(result):
    details = getattr(result, 'statusDetails', None)
    if details:
        for attribute in ('message', 'trace'):
            value = getattr(details, attribute, None)
            if value:
                setattr(details, attribute, redactor.clean(value))
    for parameter in getattr(result, 'parameters', []) or []:
        parameter.value = redactor.clean(parameter.value)
    for step in getattr(result, 'steps', []) or []:
        step.name = redactor.clean(step.name)
        sanitize_result(step)


class BaucenterLogListener:
    def __init__(self):
        self.steps = {}
        self.log = logging.getLogger('automation.baucenter.steps')

    @allure_commons.hookimpl
    def start_step(self, uuid, title, params):
        self.steps[uuid] = title
        self.log.info('STEP %s', title)  # Parameter values are not logged.

    @allure_commons.hookimpl
    def stop_step(self, uuid, exc_type, exc_val, exc_tb):
        title = self.steps.pop(uuid, 'step')
        if exc_type:
            self.log.error('STEP FAILED %s; exception=%s', title, exc_type.__name__)
        else:
            self.log.debug('STEP DONE %s', title)

    @allure_commons.hookimpl(tryfirst=True)
    def report_result(self, result):
        sanitize_result(result)

    @allure_commons.hookimpl(tryfirst=True)
    def report_container(self, container):
        for fixture in [*(container.befores or []), *(container.afters or [])]:
            sanitize_result(fixture)
